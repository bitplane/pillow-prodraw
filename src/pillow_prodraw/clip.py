"""Reads Professional Draw clip files into plain objects.

Lengths are in file units, 76800 to the inch, with y pointing down. See
docs/format.md for the layout and where each fact about it comes from.
"""

import struct
from dataclasses import dataclass, field

UNITS_PER_INCH = 76800
ANGLE_SCALE = 10000  # angles are stored as radians times this

MAGIC = b"PDPF"

# Object flags
CLOSED = 0x00000010
COMPOUND = 0x00028000  # a contour of a shape made of several, such as a letter
COMPOUND_START = 0x00002000
COMPOUND_END = 0x00000400

NO_FILL = 0
SOLID_FILL = 1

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


@dataclass
class Clip:
    name: str
    objects: list


@dataclass
class ClipFile:
    colours: dict  # name to RGB
    clips: list

    @classmethod
    def parse(cls, data):
        """Read a whole clip file."""
        return _Parser(data).file()


def accepts(prefix):
    return prefix[:4] == MAGIC and prefix[8:12] in (b"COLR", b"CFIN")


def _rgb(levels):
    return tuple(min(level, 15) * 17 for level in levels)


def _text(data):
    return data.split(b"\0")[0].decode("latin-1")


class _Parser:
    def __init__(self, data):
        if not accepts(data):
            raise FormatError("Not a Professional Draw clip file")
        self.chunks = self._chunks(data)
        self.tag = self.data = None
        self.palette = []
        self.advance()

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

    def advance(self):
        self.tag, self.data = next(self.chunks, (None, b""))

    def expect(self, tag):
        if self.tag != tag:
            raise FormatError(f"Expected {tag!r}, found {self.tag!r}")
        data = self.data
        self.advance()
        return data

    def unpack(self, tag, layout):
        """Read a required chunk that starts with these fields."""
        return self.fields(tag, self.expect(tag), layout)

    @staticmethod
    def fields(tag, data, layout):
        if len(data) < struct.calcsize(layout):
            raise FormatError(f"{tag!r} chunk is too short")
        return struct.unpack_from(layout, data)

    def file(self):
        colours = {}
        while self.tag == b"COLR":
            name, rgb = self.colour()
            self.palette.append(rgb)
            colours[name] = rgb
        self.expect(b"CFIN")
        clips = []
        while self.tag == b"CLIP":
            clips.append(self.clip())
        self.expect(b"CLFN")
        if not clips:
            raise FormatError("Clip file has no clips")
        return ClipFile(colours, clips)

    def colour(self):
        self.expect(b"COLR")
        name = _text(self.expect(b"CNAM"))
        rgb = _rgb(self.unpack(b"SRGB", ">3H"))
        # Print separations and screens, which RGB output has no use for.
        while self.tag in (b"PYMC", b"YMCK", b"CFLG", b"CSCR", b"FSCR"):
            self.advance()
        return name, rgb

    def clip(self):
        self.expect(b"CLIP")
        name = _text(self.expect(b"CLNM"))
        self.expect(b"VBOX")
        self.expect(b"DBOX")
        objects = []
        while self.tag == b"OBJ ":
            objects.append(self.object())
        self.expect(b"OFIN")
        return Clip(name, objects)

    def paint(self, inline_tag):
        """Read the inline colour that stands in for one missing from the palette."""
        if self.tag != inline_tag:
            return None
        return _rgb(self.unpack(inline_tag, ">3B"))

    def indexed(self, index, inline):
        if inline is not None:
            return inline
        if index >= len(self.palette):
            raise FormatError(f"Colour {index} isn't in the palette")
        return self.palette[index]

    def object(self):
        kind = self.expect(b"OBJ ")
        self.expect(b"VBOX")
        bounds = self.unpack(b"DBOX", ">4i")
        (flags,) = self.unpack(b"OFLG", ">I")

        inline = self.paint(b"LCOL")
        line = self.expect(b"LINE")
        index, style, low_style, width = self.fields(b"LINE", line, ">HBBi")
        line_colour = self.indexed(index, inline)
        # PDraw 3 writes the style in the high byte, and the top byte of the
        # width, which is always 0, in the low one.
        style = style or low_style
        dashes = list(self.fields(b"LINE", line, ">8x6i")) if len(line) >= 32 else []

        inline = self.paint(b"FCOL")
        index, fill = self.unpack(b"FILL", ">HH")
        fill_colour = self.indexed(index, inline)

        inline = self.paint(b"GCOL")
        gradient = self.gradient(inline) if self.tag == b"GRAD" else None

        character = None
        if self.tag == b"STXT":
            character = self.unpack(b"STXT", ">16xc")[0].decode("latin-1")

        shape = self.shape(kind, self.expect(b"DATA"))
        self.expect(b"OEND")
        return DrawObject(
            shape=shape,
            bounds=bounds,
            flags=flags,
            line_colour=line_colour,
            line_width=max(0, width),
            line_style=style,
            dashes=dashes,
            fill=fill,
            fill_colour=fill_colour,
            gradient=gradient,
            character=character,
        )

    def gradient(self, inline):
        index, kind, steps, x, y, angle = self.unpack(b"GRAD", ">HHHhhi")
        return Gradient(
            colour=self.indexed(index, inline),
            kind=kind,
            steps=steps,
            centre=(x / 1000, y / 1000),
            angle=angle / ANGLE_SCALE * 57.29577951308232,
        )

    def shape(self, kind, data):
        if kind == b"BEZ4":
            (count,) = self.fields(kind, data, ">H")
            values = self.fields(kind, data, f">2x{count * 6}i")
            points = list(zip(values[::2], values[1::2], strict=True))
            return Bezier([tuple(points[i : i + 3]) for i in range(0, len(points), 3)])
        if kind == b"CIRC":
            # The last two values are the ends of an arc, which printing ignores.
            x, y, across, down, angle = self.fields(kind, data, ">5i")
            return Ellipse((x, y), (abs(across), abs(down)), angle / ANGLE_SCALE)
        if kind == b"GRID":
            *values, rows, columns = self.fields(kind, data, ">8i2H")
            return Grid(list(zip(values[::2], values[1::2], strict=True)), rows, columns)
        raise FormatError(f"Unknown object type {kind!r}")
