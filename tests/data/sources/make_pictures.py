"""Makes picture.iff, a small Amiga picture, and picture.eps."""

import struct
import sys
from pathlib import Path

WIDTH, HEIGHT = 160, 100
PALETTE = [(255, 255, 255), (0, 0, 0), (221, 34, 34), (34, 68, 204)]


def colour(x, y):
    if (x - 45) ** 2 + (y - 50) ** 2 < 32**2:
        return 2 if (x - 45) ** 2 + (y - 50) ** 2 >= 15**2 else 0
    if 95 <= x <= 145 and 80 - (x - 95) * 6 // 5 <= y <= 80 and y >= 20:
        return 3
    return 1 if 90 <= y < 95 and 10 <= x < 150 else 0


def chunk(tag, data):
    return tag + struct.pack(">I", len(data)) + data + b"\0" * (len(data) % 2)


rows = []
for y in range(HEIGHT):
    for plane in range(2):
        bits = "".join(str(colour(x, y) >> plane & 1) for x in range(WIDTH))
        rows.append(int(bits, 2).to_bytes(WIDTH // 8, "big"))
header = struct.pack(">HHhhBBBxHBBhh", WIDTH, HEIGHT, 0, 0, 2, 0, 0, 0, 10, 11, 640, 400)
body = chunk(b"BMHD", header) + chunk(b"CMAP", bytes(sum(PALETTE, ()))) + chunk(b"CAMG", struct.pack(">I", 0x8004))
body += chunk(b"BODY", b"".join(rows))
folder = Path(sys.argv[1])
(folder / "picture.iff").write_bytes(chunk(b"FORM", b"ILBM" + body))
(folder / "picture.eps").write_text(
    "%!PS-Adobe-2.0 EPSF-1.2\n%%BoundingBox: 0 0 72 72\n%%EndComments\n10 10 52 52 rectfill\nshowpage\n"
)
