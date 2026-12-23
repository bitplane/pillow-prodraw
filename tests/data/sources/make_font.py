"""Makes Blocks.pdfont, a small font drawn for these tests."""

import struct
import sys

EM = 4080
CAP = 2800
CURVE = 0.5523  # handle length that makes a quarter circle


def line(*points):
    """A closed path of straight lines."""
    points = [*points, points[0]]
    return [(point, point, point) for point in points]


def oval(x, y, across, down):
    a, d = round(across * CURVE), round(down * CURVE)
    knots = [
        ((x, y - down), (x - a, y - down), (x + a, y - down)),
        ((x + across, y), (x + across, y - d), (x + across, y + d)),
        ((x, y + down), (x + a, y + down), (x - a, y + down)),
        ((x - across, y), (x - across, y + d), (x - across, y - d)),
    ]
    return [*knots, knots[0]]


# Character: width and contours, with y going down from the baseline.
LETTERS = {
    " ": (1400, []),
    "A": (
        2800,
        [
            line((100, 0), (1100, -CAP), (1700, -CAP), (2700, 0), (2100, 0), (1880, -620), (920, -620), (700, 0)),
            line((1120, -1160), (1400, -2000), (1680, -1160)),
        ],
    ),
    "D": (
        2700,
        [
            [
                ((300, 0),) * 3,
                ((300, -CAP),) * 3,
                ((1100, -CAP), (1100, -CAP), (1950, -CAP)),
                ((2450, -1400), (2450, -2200), (2450, -600)),
                ((1100, 0), (1950, 0), (1100, 0)),
                ((300, 0),) * 3,
            ],
            line((900, -560), (1300, -560), (1800, -1100), (1800, -1700), (1300, -2240), (900, -2240)),
        ],
    ),
    "O": (3100, [oval(1550, -1400, 1350, 1400), oval(1550, -1400, 720, 800)]),
    "P": (
        2500,
        [
            line(
                (300, 0), (300, -CAP), (1900, -CAP), (2300, -2400), (2300, -1500), (1900, -1100), (900, -1100), (900, 0)
            ),
            line((900, -1650), (1650, -1650), (1650, -2250), (900, -2250)),
        ],
    ),
    "i": (1100, [line((280, 0), (280, -1900), (820, -1900), (820, 0)), oval(550, -2450, 300, 300)]),
    "g": (
        2300,
        [
            line(
                (250, 100), (250, -1900), (2050, -1900), (2050, 800), (400, 800), (400, 350), (1500, 350), (1500, 100)
            ),
            line((800, -400), (1500, -400), (1500, -1400), (800, -1400)),
        ],
    ),
}
HOLES = set("ADOPg")


def chunk(tag, data=b""):
    return tag + struct.pack(">I", len(data)) + data


def character(name, width, contours):
    parts = [
        chunk(b"CLIP"),
        chunk(b"CLNM", name.encode("latin-1").ljust(4, b"\0")),
        chunk(b"VBOX", struct.pack(">4i", 0, 0, width, 0)),
    ]
    for number, contour in enumerate(contours or [[]]):
        parts += [chunk(b"OBJ ", b"BEZ4"), chunk(b"OFLG", struct.pack(">I", 0x20814))]
        if contour:
            parts.append(chunk(b"FILL", struct.pack(">2H", number > 0 and name in HOLES, 1)))
        values = [value for knot in contour for point in knot for value in point]
        parts += [chunk(b"DATA", struct.pack(f">H{len(values)}h", len(contour), *values)), chunk(b"OEND")]
    return b"".join([*parts, chunk(b"OFIN")])


body = b"".join(character(name, *glyph) for name, glyph in sorted(LETTERS.items())) + chunk(b"CLFN")
with open(sys.argv[1], "wb") as file:
    file.write(b"PDFF" + struct.pack(">I", len(body) + 4) + body)
