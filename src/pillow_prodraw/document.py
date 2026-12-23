"""Reads Professional Draw 2 and 3 documents.

A document is made of copies of the program's structs, so the offsets here are
those of its memory. Each chunk ends with the sum so far of all its bytes, which
catches a wrong length straight away. See docs/format.md for the layout.
"""

import struct
from dataclasses import dataclass, field

from pillow_prodraw import clip
from pillow_prodraw.clip import FormatError

SIGNATURE = b"Professional Draw"
HEADER_SIZE = 106
COLOUR_SIZE = 72
NAME_SIZE = 32
DOCUMENT_SIZE = 258
BITMAP_SIZE = 300
EPS_SIZE = 536

# Object flags
HAS_BITMAP = 0x00000008
HAS_SHAPE = 0x00000800
HAS_EPS = 0x00010000

BEZIER = 8
ELLIPSE = 7
GRID = 9
SHAPES = {BEZIER: b"BEZ4", ELLIPSE: b"CIRC", GRID: b"GRID"}


@dataclass
class Page:
    size: tuple
    objects: list
    missing: list = field(default_factory=list)  # kinds of object kept in other files


@dataclass
class Document:
    title: str
    author: str
    colours: dict  # name to RGB
    pages: list
    bitmaps: int = 0  # how many bitmap files it refers to

    @classmethod
    def parse(cls, data):
        """Read a whole document."""
        return _Parser(data).document()


def accepts(prefix):
    return prefix[:3] == b"\x08\x08\x09" and prefix[4:].startswith(SIGNATURE[: len(prefix) - 4]) and len(prefix) > 4


class _Parser:
    def __init__(self, data):
        if not accepts(data[:HEADER_SIZE]):
            raise FormatError("Not a Professional Draw document")
        self.data = data
        self.offset = 0
        header = self.take(HEADER_SIZE)
        if header[3] == 0x0E:
            self.box_size, self.page_size, extra = 154, 86, 0
        elif header[3] == 0x0F:
            self.box_size, colour_size, self.page_size = struct.unpack(">3I", self.take(24)[:12])
            if self.box_size < 180 or self.page_size < 86 or colour_size != COLOUR_SIZE:
                raise FormatError("Document has unknown record sizes")
            extra = 22
        else:
            raise FormatError("Only Professional Draw 2 and 3 documents can be read")
        self.palette_offset = 130 + extra + self.page_size + self.box_size
        self.checked = self.offset
        self.total = 0
        self.palette = {}

    def take(self, size):
        end = self.offset + size
        if end > len(self.data):
            raise FormatError("Truncated document")
        result = self.data[self.offset : end]
        self.offset = end
        return result

    def number(self):
        return struct.unpack(">H", self.take(2))[0]

    def begin(self, tag):
        """Start a chunk, returning its length."""
        found, length = struct.unpack(">4sI", self.take(8))
        if found != tag:
            raise FormatError(f"Expected {tag!r}, found {found!r}")
        return length

    def check(self):
        """Compare the sum of all bytes since the header, as signed, with the file's."""
        for byte in self.data[self.checked : self.offset]:
            self.total += byte - 256 if byte > 127 else byte
        self.checked = self.offset
        (expected,) = struct.unpack(">I", self.take(4))
        if expected != self.total & 0xFFFFFFFF:
            raise FormatError("Document is damaged: its checksum is wrong")

    def document(self):
        self.settings()
        self.begin(b"PDOC")
        details = self.take(DOCUMENT_SIZE)
        page_count, bitmap_count = self.number(), self.number()
        self.check()
        self.page()  # the artboard around the pages, which doesn't print
        pages = [self.page() for _ in range(page_count)]
        for _ in range(bitmap_count):
            self.begin(b"PBMG")
            self.take(BITMAP_SIZE)
            self.check()
        self.check()
        if not pages:
            raise FormatError("Document has no pages")
        return Document(clip.text(details[4:84]), clip.text(details[90:170]), self.palette, pages, bitmap_count)

    def settings(self):
        length = self.begin(b"PENV")
        end = self.offset + length - 4
        self.take(self.palette_offset)
        for _ in range(self.number()):
            colour = self.take(COLOUR_SIZE)
            self.palette[clip.text(colour[14:46])] = clip.rgb(struct.unpack_from(">3H", colour, 46))
        if self.offset > end:
            raise FormatError("Document settings are too short")
        self.take(end - self.offset)
        self.check()

    def page(self):
        self.begin(b"PPAG")
        details = self.take(self.page_size)
        count = self.number()
        self.check()
        page = Page(struct.unpack_from(">2i", details, 14), [])
        for _ in range(count):
            self.object(page)
        return page

    def object(self, page):
        self.begin(b"PBOX")
        box = self.take(self.box_size)
        self.check()
        (flags,) = struct.unpack_from(">I", box, 96)
        if flags & HAS_SHAPE:
            page.objects.append(self.shape(box, flags))
        elif flags & HAS_EPS:
            self.begin(b"PEPS")
            self.take(EPS_SIZE)
            self.check()
            page.missing.append("eps")
        elif flags & HAS_BITMAP:
            page.missing.append("bitmap")

    def shape(self, box, flags):
        # The length leaves out the gradient's colour name, so it's no use here.
        self.begin(b"PSGR")
        kind, count = struct.unpack(">2H", self.take(4))
        if kind not in SHAPES:
            raise FormatError(f"Unknown object type {kind}")
        if kind == BEZIER:
            shape = clip.shape(SHAPES[kind], struct.pack(">H", count) + self.take(count * 24))
        else:
            shape = clip.shape(SHAPES[kind], self.take(28 if kind == ELLIPSE else 36))
        has_gradient = self.box_size > 154
        names = [clip.text(self.take(NAME_SIZE)) for _ in range(3 if has_gradient else 2)]
        self.check()

        fill, style, width = struct.unpack_from(">BBi", box, 64)
        gradient = None
        if has_gradient and fill == 2:
            x, y, angle, steps = struct.unpack_from(">hhhH", box, 172)
            gradient = clip.Gradient(
                colour=self.colour(box, 154, names[2]),
                kind=box[170],
                steps=steps,
                centre=(x / 1000, y / 1000),
                angle=angle / 10,
            )
        return clip.DrawObject(
            shape=shape,
            bounds=struct.unpack_from(">4i", box, 28),
            flags=flags,
            line_colour=self.colour(box, 104, names[0]),
            line_width=max(0, width),
            line_style=style,
            dashes=list(struct.unpack_from(">6i", box, 72)),
            fill=fill,
            fill_colour=self.colour(box, 120, names[1]),
            gradient=gradient,
            character=chr(box[152]) if flags & clip.TEXT and flags & clip.COMPOUND_START else None,
        )

    def colour(self, box, offset, name):
        """An object's colour, from the palette unless it has one of its own."""
        (index,) = struct.unpack_from(">H", box, offset)
        if index != 0xFFFF and name in self.palette:
            return self.palette[name]
        return clip.rgb(box[offset + 2 : offset + 5])
