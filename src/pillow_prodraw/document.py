"""Reads Professional Draw documents and single page files.

These are made of copies of the program's structs, so the offsets here are
those of its memory. Each chunk ends with the sum so far of all its bytes, which
catches a wrong length straight away. See docs/format.md for the layout.
"""

import datetime
import math
import struct
from dataclasses import dataclass, field

from pillow_prodraw import clip
from pillow_prodraw.clip import FormatError

SIGNATURE = b"Professional Draw"
DOCUMENTS = {b"\x08\x08\x09\x0c": 1, b"\x08\x08\x09\x0e": 2, b"\x08\x08\x09\x0f": 3}
PAGES = {b"\x0c\x09\x08\x08": 1, b"\x0e\x09\x08\x08": 2, b"\x0f\x09\x08\x08": 3}
HEADER_SIZE = 106
NAME_SIZE = 32
DOCUMENT_SIZE = 258
BITMAP_SIZE = 300
EPS_SIZE = 536

ALPHA = 1.1
EPOCH = datetime.datetime(1978, 1, 1)

# Version 1 files leave these out of their palette.
BUILT_IN = {"Black": (0, 0, 0), "White": (255, 255, 255)} | {
    f"Grey {percent}%": (level * 17,) * 3
    for percent, level in ((87, 2), (73, 4), (60, 6), (47, 8), (33, 10), (20, 12), (7, 14))
}
# The German version's names. No file has shown what it called the greys.
GERMAN = {"Schwarz": BUILT_IN["Black"], "Weiß": BUILT_IN["White"]}

# Object flags
HAS_BITMAP = 0x00000008
HAS_SHAPE = 0x00000800
HAS_EPS = 0x00010000

BEZIER = 8
ELLIPSE = 7
GRID = 9
SHAPES = {BEZIER: b"BEZ4", ELLIPSE: b"CIRC", GRID: b"GRID"}


@dataclass
class LinkedFile:
    """A picture on a page that's kept in a file of its own."""

    kind: str  # "bitmap" or "eps"
    bounds: tuple
    path: str = ""  # on the Amiga it was made on
    angle: float = 0  # degrees anticlockwise around the middle of its bounds


@dataclass
class Page:
    size: tuple
    objects: list
    missing: list = field(default_factory=list)  # the LinkedFiles, which aren't drawn


@dataclass
class Document:
    title: str
    author: str
    colours: dict  # name to RGB
    pages: list
    bitmaps: int = 0  # how many bitmap files it refers to
    comment: str = ""
    created: datetime.datetime | None = None  # in the Amiga's local time
    saved: datetime.datetime | None = None

    @classmethod
    def parse(cls, data):
        """Read a whole document."""
        return _Parser(data).document()


def accepts(prefix):
    name = prefix[4 : 4 + len(SIGNATURE)]
    return prefix[:4] in DOCUMENTS | PAGES and name != b"" and SIGNATURE.startswith(name)


def _date(seconds):
    """Amiga time. Machines without a clock started from 0."""
    return EPOCH + datetime.timedelta(seconds=seconds) if seconds else None


def _angle(data):
    """Degrees anticlockwise, from radians clockwise as a Motorola fast float."""
    mantissa, exponent = int.from_bytes(data[:3], "big"), data[3]
    turn = math.degrees(math.ldexp(mantissa, (exponent & 0x7F) - 64 - 24))
    return round(turn if exponent & 0x80 else -turn, 2) % 360


class _Parser:
    def __init__(self, data):
        if not accepts(data):
            raise FormatError("Not a Professional Draw document")
        self.data = data
        self.offset = 0
        magic = self.take(HEADER_SIZE)[:4]
        self.is_page = magic in PAGES
        self.version = (DOCUMENTS | PAGES)[magic]
        if self.version == 1:
            self.box_size, self.colour_size, self.page_size = 104, 64, 86
            settings = 142
        elif self.version == 2 and self.data[4:].startswith(SIGNATURE + b" V1.1"):
            # An alpha of 2.0, which PDraw itself can't read any more.
            self.version = ALPHA
            self.box_size, self.colour_size, self.page_size = 146, 64, 86
            settings = 142
        elif self.version == 2:
            self.box_size, self.colour_size, self.page_size = 154, 72, 86
            settings = 130
        else:
            self.box_size, self.colour_size, self.page_size = struct.unpack(">3I", self.take(24)[:12])
            settings = 152
            if self.box_size < 180 or self.page_size < 86 or self.colour_size != 72:
                raise FormatError("Document has unknown record sizes")
        self.palette_offset = settings + self.page_size + self.box_size
        self.checked = self.offset
        self.total = 0
        self.links = {}
        self.palette = dict(BUILT_IN) if self.version < 2 else {}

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
        if self.is_page:
            return self.page_file()
        self.settings()
        self.begin(b"PDOC")
        details = self.take(DOCUMENT_SIZE)
        page_count, bitmap_count = self.number(), self.number()
        self.check()
        self.page()  # the artboard around the pages, which doesn't print
        pages = [self.page() for _ in range(page_count)]
        self.bitmaps(bitmap_count)
        if not pages:
            raise FormatError("Document has no pages")
        created, saved = struct.unpack_from(">2I", details, 250)
        return Document(
            title=clip.text(details[4:84]),
            author=clip.text(details[90:170]),
            colours=self.palette,
            pages=pages,
            bitmaps=bitmap_count,
            comment=clip.text(details[170:250]),
            created=_date(created),
            saved=_date(saved),
        )

    def page_file(self):
        length = self.begin(b"PPNV")
        end = self.offset + length
        self.colours()
        bitmap_count = self.number()
        if self.offset + 4 != end:
            raise FormatError("Page settings are the wrong size")
        self.check()
        page = self.page()
        self.bitmaps(bitmap_count)
        return Document("", "", self.palette, [page], bitmap_count)

    def bitmaps(self, count):
        for _ in range(count):
            self.begin(b"PBMG")
            details = self.take(BITMAP_SIZE)
            self.check()
            # They're matched by what was a pointer in PDraw's memory.
            if details[28:32] in self.links:
                self.links[details[28:32]].path = clip.text(details[44:])
        self.check()

    def settings(self):
        length = self.begin(b"PENV")
        end = self.offset + length - 4
        self.take(self.palette_offset)
        self.colours()
        if self.offset > end:
            raise FormatError("Document settings are too short")
        self.take(end - self.offset)
        self.check()

    def colours(self):
        for _ in range(self.number()):
            colour = self.take(self.colour_size)
            self.palette[clip.text(colour[14:46])] = clip.rgb(struct.unpack_from(">3H", colour, 46))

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
        (flags,) = struct.unpack_from(">I", box, 120 if self.version == ALPHA else 96)
        if flags & HAS_SHAPE:
            page.objects.append(self.shape(box, flags))
        elif flags & HAS_EPS:
            self.begin(b"PEPS")
            details = self.take(EPS_SIZE)
            self.check()
            link = LinkedFile("eps", struct.unpack_from(">4i", box, 28), clip.text(details[16:]))
            link.angle = _angle(details[528:532]) if self.version == 3 else 0
            page.missing.append(link)
        elif flags & HAS_BITMAP:
            link = LinkedFile("bitmap", struct.unpack_from(">4i", box, 28))
            link.angle = _angle(box[88:92]) if self.version == 3 else 0
            page.missing.append(link)
            self.links[box[100:104]] = link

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
        has_gradient = self.version == 3
        names = [clip.text(self.take(NAME_SIZE)) for _ in range(3 if has_gradient else 2)]
        self.check()

        if self.version == ALPHA:
            return clip.DrawObject(
                shape=shape,
                bounds=struct.unpack_from(">4i", box, 28),
                flags=flags,
                line_colour=clip.rgb(box[62:65]),
                line_width=max(0, struct.unpack_from(">i", box, 90)[0]),
                line_style=box[89],
                fill=box[88],
                fill_colour=clip.rgb(box[76:79]),
            )
        fill, style, width = struct.unpack_from(">BBi", box, 64)
        gradient = None
        if has_gradient and fill == clip.GRADIENT_FILL:
            x, y, angle, steps = struct.unpack_from(">hhhH", box, 172)
            gradient = clip.Gradient(
                colour=self.colour(box, 154, names[2]),
                kind=box[170],
                steps=steps,
                centre=(x / 1000, y / 1000),
                angle=angle / 10,
            )
        starts_letter = self.version >= 2 and flags & clip.TEXT and flags & clip.COMPOUND_START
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
            character=chr(box[152]) if starts_letter else None,
            baseline=struct.unpack_from(">4i", box, 136) if starts_letter else None,
        )

    def colour(self, box, offset, name):
        """An object's colour, from the palette unless it has one of its own."""
        if self.version == 1:
            return self.palette.get(name, GERMAN.get(name, (0, 0, 0)))
        (index,) = struct.unpack_from(">H", box, offset)
        if index != 0xFFFF and name in self.palette:
            return self.palette[name]
        return clip.rgb(box[offset + 2 : offset + 5])
