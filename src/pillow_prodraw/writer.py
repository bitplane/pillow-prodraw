"""Writes clip files, as PDraw 3.03 does at 0x6f1a0."""

import math
import struct

from pillow_prodraw import clip as model

FULL_CIRCLE = 62831


def _chunk(tag, layout="", *values):
    data = struct.pack(">" + layout, *values)
    return tag + struct.pack(">I", len(data)) + data


def _name(tag, name):
    data = name.encode("latin-1", "replace")[:31]
    return _chunk(tag, f"{len(data) + len(data) % 2}s", data)


def _levels(colour):
    return tuple(round(value / 17) for value in colour)


def _colour(name, levels):
    inks = [round((15 - level) * 1023 / 15) for level in reversed(levels)]
    black = [0, 0, 0, 1023]
    return b"".join(
        (
            _chunk(b"COLR"),
            _name(b"CNAM", name),
            _chunk(b"SRGB", "4H", *levels, 0),
            _chunk(b"PYMC", "4H", *inks, 0 if any(levels) else 1023),
            _chunk(b"YMCK", "4H", *([*inks, 0] if any(levels) else black)),
            _chunk(b"CFLG", "H", 0x88),
            _chunk(b"CSCR", "2H", 45, 60),
            _chunk(b"FSCR", "2I", 0xB4000046, 0xF0000046),  # the same, as Motorola floats
        )
    )


def _box(tag, bounds):
    return _chunk(tag, "4i", *map(round, bounds))


def _union(boxes):
    if not boxes:
        return (0, 0, 0, 0)
    lefts, tops, rights, bottoms = zip(*boxes, strict=True)
    return min(lefts), min(tops), max(rights), max(bottoms)


def _from(origin, points):
    return tuple(value - origin[i % 2] for i, value in enumerate(points))


def _shape(shape):
    if isinstance(shape, model.Bezier):
        values = [round(value) for knot in shape.knots for point in knot for value in point]
        return b"BEZ4", _chunk(b"DATA", f"H{len(values)}i", len(shape.knots), *values)
    if isinstance(shape, model.Ellipse):
        angle = round(shape.angle * model.ANGLE_SCALE)
        return b"CIRC", _chunk(b"DATA", "7i", *map(round, (*shape.centre, *shape.radii)), angle, 0, FULL_CIRCLE)
    corners = [round(value) for corner in shape.corners for value in corner]
    return b"GRID", _chunk(b"DATA", "8i2H", *corners, shape.rows, shape.columns)


def _object(item, palette, origin):
    bounds = _from(origin, item.bounds)
    kind, data = _shape(item.shape)
    dashes = [*map(round, item.dashes), 0, 0, 0, 0, 0, 0][:6]
    parts = [
        _chunk(b"OBJ ", "4s", kind),
        _box(b"VBOX", bounds),
        _box(b"DBOX", bounds),
        _chunk(b"OFLG", "I", item.flags),
        _chunk(b"LINE", "HBxi6i", palette[_levels(item.line_colour)], item.line_style, round(item.line_width), *dashes),
        _chunk(b"FILL", "2H", palette[_levels(item.fill_colour)], min(item.fill, model.SOLID_FILL)),
    ]
    if item.gradient:
        gradient = item.gradient
        parts.append(
            _chunk(
                b"GRAD",
                "3H2hi",
                palette[_levels(gradient.colour)],
                gradient.kind,
                gradient.steps,
                *(round(value * 1000) for value in gradient.centre),
                round(math.radians(gradient.angle) * model.ANGLE_SCALE),
            )
        )
    if item.character is not None:
        baseline = _from(origin, item.baseline or (*origin, *origin))
        parts.append(_chunk(b"STXT", "4icx", *map(round, baseline), item.character.encode("latin-1")))
    return b"".join((*parts, data, _chunk(b"OEND")))


def clip_file(file):
    """The bytes of a clip file."""
    colours = {name: _levels(colour) for name, colour in file.colours.items()}
    known = set(colours.values())
    for clip in file.clips:
        for item in clip.objects:
            used = [item.line_colour, item.fill_colour, *([item.gradient.colour] if item.gradient else [])]
            for levels in map(_levels, used):
                if levels not in known:
                    known.add(levels)
                    colours["r{:02}g{:02}b{:02}".format(*levels)] = levels
    palette = {}
    for index, levels in enumerate(colours.values()):
        palette.setdefault(levels, index)

    parts = [_colour(name, levels) for name, levels in colours.items()]
    parts.append(_chunk(b"CFIN"))
    for clip in file.clips:
        left, top, right, bottom = _union([item.bounds for item in clip.objects])
        size = (0, 0, right - left, bottom - top)
        parts += [
            _chunk(b"CLIP"),
            _name(b"CLNM", clip.name),
            _box(b"VBOX", size),
            _box(b"DBOX", size),
            *(_object(item, palette, (left, top)) for item in clip.objects),
            _chunk(b"OFIN"),
        ]
    parts.append(_chunk(b"CLFN"))
    body = b"".join(parts)
    return model.MAGIC + struct.pack(">I", len(body) + 8) + body
