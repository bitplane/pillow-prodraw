"""Reads Professional Draw clip files into plain objects.

Lengths are in file units, 76800 to the inch, with y pointing down. See
docs/format.md for the layout and where each fact about it comes from.
"""

import math
import struct
from dataclasses import dataclass, field, replace

UNITS_PER_INCH = 76800
ANGLE_SCALE = 10000  # angles are stored as radians times this

MAGIC = b"PDPF"
FONT_MAGIC = b"PDFF"

# Object flags
CLOSED = 0x00000010
COMPOUND = 0x00028000  # a contour of a shape made of several, such as a letter
TEXT = 0x00020000
COMPOUND_START = 0x00002000
COMPOUND_END = 0x00000400

NO_FILL = 0
SOLID_FILL = 1
GRADIENT_FILL = 2

RADIAL = 1
LINEAR = 2

# Line styles
MITER = 0
ROUND = 1
BEVEL = 2
SEPARATE = 3  # each segment is stroked on its own, without joins


class FormatError(ValueError):
    """The file isn't a clip file, or is damaged."""


@dataclass
class Bezier:
    """Knots of (point, incoming handle, outgoing handle), relative to the origin."""

    knots: list


@dataclass
class Ellipse:
    centre: tuple
    radii: tuple
    angle: float  # radians, clockwise on the page


@dataclass
class Grid:
    corners: list
    rows: int  # lines between the first and last edges, counting both
    columns: int


@dataclass
class Gradient:
    colour: tuple
    kind: int
    steps: int
    centre: tuple  # -1 to 1 across the bounds
    angle: float  # degrees


@dataclass
class DrawObject:
    shape: Bezier | Ellipse | Grid
    bounds: tuple  # of the geometry including handles; its corner is the origin
    flags: int = 0
    line_colour: tuple = (0, 0, 0)
    line_width: int = 0
    line_style: int = MITER
    dashes: list = field(default_factory=list)
    fill: int = NO_FILL
    fill_colour: tuple = (0, 0, 0)
    gradient: Gradient | None = None
    character: str | None = None
    baseline: tuple | None = None  # start and end points, for the first contour of a letter


@dataclass
class Clip:
    name: str
    objects: list
    width: int | None = None  # how far to move along after it, in a font


@dataclass
class ClipFile:
    colours: dict  # name to RGB
    clips: list

    @classmethod
    def parse(cls, data):
        """Read a whole clip file."""
        return _Parser(data).file()

    def to_bytes(self):
        """Write a clip file as PDraw 3 does. Colours are rounded to its 16 levels."""
        from pillow_prodraw import writer

        return writer.clip_file(self)


def accepts(prefix):
    return (prefix[:4] == MAGIC and prefix[8:12] in (b"COLR", b"CFIN")) or (
        prefix[:4] == FONT_MAGIC and prefix[8:12] == b"CLIP"
    )


def rgb(levels):
    return tuple(min(level, 15) * 17 for level in levels)


def text(data):
    return data.split(b"\0")[0].decode("latin-1")


def _fields(tag, data, layout):
    if len(data) < struct.calcsize(layout):
        raise FormatError(f"{tag!r} chunk is too short")
    return struct.unpack_from(layout, data)


def shape(kind, data, scale=(1, 1), number="i"):
    """Read the geometry of an object."""

    def pairs(values):
        return [(x * scale[0], y * scale[1]) for x, y in zip(values[::2], values[1::2], strict=True)]

    if kind == b"BEZ4":
        (count,) = _fields(kind, data, ">H")
        values = _fields(kind, data, f">2x{count * 6}{number}")
        points = pairs(values)
        return Bezier([tuple(points[i : i + 3]) for i in range(0, len(points), 3)])
    if kind == b"CIRC":
        # The last two values are the ends of an arc, which printing ignores.
        x, y, across, down, angle = _fields(kind, data, ">5i")
        centre, (across, down) = pairs((x, y, across, down))
        return Ellipse(centre, (abs(across), abs(down)), angle / ANGLE_SCALE)
    if kind == b"GRID":
        *values, rows, columns = _fields(kind, data, ">8i2H")
        return Grid(pairs(values), rows, columns)
    # PDraw keeps an object it doesn't know, but has nothing to draw for it.
    return Bezier([])


def _extent(geometry):
    """The box around an object, for one that came without."""
    if isinstance(geometry, Ellipse):
        (x, y), (across, down) = geometry.centre, geometry.radii
        reach_x = math.hypot(across * math.cos(geometry.angle), down * math.sin(geometry.angle))
        reach_y = math.hypot(across * math.sin(geometry.angle), down * math.cos(geometry.angle))
        return x - reach_x, y - reach_y, x + reach_x, y + reach_y
    points = geometry.corners if isinstance(geometry, Grid) else [point for knot in geometry.knots for point in knot]
    xs, ys = zip(*(points or [(0, 0)]), strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _moved(geometry, x, y):
    def move(points):
        return [(px - x, py - y) for px, py in points]

    if isinstance(geometry, Ellipse):
        return replace(geometry, centre=move([geometry.centre])[0])
    if isinstance(geometry, Grid):
        return replace(geometry, corners=move(geometry.corners))
    return Bezier([tuple(move(knot)) for knot in geometry.knots])


class _Parser:
    """Reads chunks as PDraw does: in any order, skipping ones it doesn't know."""

    def __init__(self, data):
        if not accepts(data):
            raise FormatError("Not a Professional Draw clip file")
        self.chunks = self._chunks(data)
        self.palette = []
        self.is_font = data[:4] == FONT_MAGIC

    @staticmethod
    def _chunks(data):
        offset = 8
        while offset < len(data):
            header = data[offset : offset + 8]
            if len(header) < 8:
                raise FormatError("Truncated chunk header")
            tag, length = struct.unpack(">4sI", header)
            offset += 8
            if length > len(data) - offset:
                raise FormatError(f"Truncated {tag!r} chunk")
            yield tag, data[offset : offset + length]
            offset += length
            if tag == b"CLFN":
                return
        raise FormatError("Clip file has no end marker")

    def file(self):
        names, clips = [], []
        for tag, data in self.chunks:
            if tag == b"COLR":
                names.append("")
                self.palette.append((0, 0, 0))
            elif tag == b"CNAM" and names:
                names[-1] = text(data)
            elif tag == b"SRGB" and names:
                self.palette[-1] = rgb(_fields(tag, data, ">3H"))
            elif tag == b"CLIP":
                clips.append(self.clip())
        if not clips:
            raise FormatError("Clip file has no clips")
        return ClipFile(dict(zip(names, self.palette, strict=True)), clips)

    def clip(self):
        clip = Clip("", [], width=0 if self.is_font else None)
        scale = (1, 1)
        for tag, data in self.chunks:
            if tag == b"CLNM":
                clip.name = text(data)
            elif tag == b"VBOX" and self.is_font:
                clip.width = _fields(tag, data, ">8xi")[0]
            elif tag == b"SCLF":
                units = _fields(tag, data, ">2i")
                if min(units) <= 0:
                    raise FormatError("Clip has a bad scale")
                scale = tuple(UNITS_PER_INCH / each for each in units)
            elif tag == b"OBJ ":
                clip.objects.append(self.object(data, scale))
            elif tag == b"OFIN":
                return clip
        raise FormatError("Clip has no end marker")

    def object(self, kind, scale):
        parts = {}
        for tag, data in self.chunks:
            if tag == b"OEND":
                break
            parts[tag] = data

        def read(tag, layout, default):
            return _fields(tag, parts[tag], layout) if tag in parts else default

        def colour(index, inline):
            if inline in parts:
                return rgb(read(inline, ">3B", None))
            return self.palette[index] if index < len(self.palette) else (0, 0, 0)

        (flags,) = read(b"OFLG", ">I", (0,))
        geometry = shape(kind, parts.get(b"DATA", b""), scale, "h" if self.is_font else "i")
        if isinstance(geometry, Bezier) and flags & CLOSED and len(geometry.knots) > 1:
            (start, _, leaving), (end, arriving, _) = geometry.knots[0], geometry.knots[-1]
            geometry.knots[0] = (start, arriving, leaving)
            geometry.knots[-1] = (end, arriving, leaving)
        if b"DBOX" in parts and b"VBOX" in parts:
            left, top, right, bottom = read(b"DBOX", ">4i", None)
            bounds = (left * scale[0], top * scale[1], right * scale[0], bottom * scale[1])
        else:
            bounds = _extent(geometry)
            geometry = _moved(geometry, *bounds[:2])

        line, style, width = read(b"LINE", ">HBxi", (0, MITER, 0))
        # Version 1 leaves out the pairs it doesn't use.
        pairs = min(3, max(0, len(parts.get(b"LINE", b"")) - 8) // 8)
        dashes = [*read(b"LINE", f">8x{pairs * 2}i", ()), *[0] * (6 - pairs * 2)] if pairs else []
        fill_index, fill = read(b"FILL", ">HH", (0, NO_FILL))
        gradient = None
        if b"GRAD" in parts:
            index, gradient_kind, steps, x, y, angle = read(b"GRAD", ">HHHhhi", None)
            gradient = Gradient(
                colour=colour(index, b"GCOL"),
                kind=gradient_kind,
                steps=steps,
                centre=(x / 1000, y / 1000),
                angle=math.degrees(angle / ANGLE_SCALE),
            )
        baseline = character = None
        if b"STXT" in parts:
            *baseline, character = read(b"STXT", ">4ic", None)
            baseline, character = tuple(baseline), character.decode("latin-1")
        return DrawObject(
            shape=geometry,
            bounds=bounds,
            flags=flags,
            line_colour=colour(line, b"LCOL"),
            line_width=max(0, width),
            line_style=style,
            dashes=dashes,
            fill=GRADIENT_FILL if gradient else fill,
            fill_colour=colour(fill_index, b"FCOL"),
            gradient=gradient,
            character=character,
            baseline=baseline,
        )
