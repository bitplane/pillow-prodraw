"""Reading and drawing documents."""

import datetime
import io
import struct
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageFilter, ImageStat

from pillow_prodraw import clip, document

DATA = Path(__file__).parent / "data"
PRINTED = [("boat-1.0", 0), ("boat-2.0", 0), ("harbour", 0), ("harbour", 1), ("shapes", 0), ("sunset", 0)]


class Builder:
    """Makes a document from parts, starting with the settings of a sample."""

    def __init__(self, pages=1, bitmaps=0):
        sample = (DATA / "boat-2.0.pdraw").read_bytes()
        self.data = sample[: sample.index(b"PDOC")]
        self.total = struct.unpack(">I", self.data[-4:])[0] + sum(struct.unpack("4b", self.data[-4:]))
        self.chunk(b"PDOC", bytes(258) + struct.pack(">2H", pages, bitmaps))

    def chunk(self, tag, data):
        body = tag + struct.pack(">I", len(data) + 4) + data
        self.total += sum(struct.unpack(f"{len(body)}b", body))
        self.seal(body)

    def seal(self, body=b""):
        checksum = struct.pack(">I", self.total & 0xFFFFFFFF)
        self.total += sum(struct.unpack("4b", checksum))
        self.data += body + checksum

    def page(self, objects=0, size=(76800, 76800)):
        self.chunk(b"PPAG", bytes(14) + struct.pack(">2i", *size) + bytes(64) + struct.pack(">H", objects))

    def box(self, flags):
        self.chunk(b"PBOX", bytes(96) + struct.pack(">I", flags) + bytes(54))


def parse(name):
    return document.Document.parse((DATA / name).read_bytes())


@pytest.mark.parametrize(
    ("name", "size", "objects"),
    [
        ("boat-1.0.pdraw", (6, 4), [6]),
        ("boat-2.0.pdraw", (6, 4), [6]),
        ("harbour.pdraw", (6, 4), [35, 15]),
        ("sunset.pdraw", (8, 5), [78]),
    ],
)
def test_samples_parse(name, size, objects):
    pages = parse(name).pages
    assert [len(page.objects) for page in pages] == objects
    assert {page.size for page in pages} == {(size[0] * 76800, size[1] * 76800)}


def test_titles_and_authors():
    assert (parse("harbour.pdraw").title, parse("harbour.pdraw").author) == ("harbour.pdraw", "Pillow tests")
    assert (parse("boat-1.0.pdraw").title, parse("boat-1.0.pdraw").author) == ("boat1", "No Author")


def test_text_keeps_its_characters():
    pages = parse("harbour.pdraw").pages
    letters = ["".join(item.character for item in page.objects if item.character) for page in pages]
    assert letters == ["PAD Oig", "ADO"]


def test_document_and_clips_agree():
    """PDraw saved the same objects both ways, but clips start at their own corner."""
    ours = parse("shapes.pdraw").pages[0].objects
    theirs = clip.ClipFile.parse((DATA / "shapes.clips").read_bytes()).clips[0].objects
    assert len(ours) == len(theirs) == 19
    for a, b in zip(ours, theirs, strict=True):
        assert a.shape == b.shape
        assert [value - 76800 for value in a.bounds] == list(b.bounds)
        assert (a.line_colour, a.line_width, a.line_style) == (b.line_colour, b.line_width, b.line_style)
        assert (a.dashes, a.fill_colour) == (b.dashes, b.fill_colour)
        if a.gradient:
            assert (a.gradient.kind, a.gradient.steps) == (b.gradient.kind, b.gradient.steps)
            assert (a.gradient.colour, a.gradient.centre) == (b.gradient.colour, b.gradient.centre)
            assert a.gradient.angle == pytest.approx(b.gradient.angle, abs=0.01)


@pytest.mark.parametrize(("name", "page"), PRINTED)
def test_matches_what_professional_draw_prints(name, page):
    printed = Image.open(DATA / "printed" / f"{name}-{page + 1}.png").convert("RGB")
    with Image.open(DATA / f"{name}.pdraw") as image:
        image.seek(page)
        assert image.size == printed.size
        # Draw it bigger and shrink it, so that smoothing hardly matters.
        image.load(size=(printed.width * 3, printed.height * 3))
        difference = ImageChops.difference(image.reduce(3), printed).convert("L").histogram()
    assert sum(difference[40:]) < 0.0005 * printed.width * printed.height
    assert not any(difference[80:])


@pytest.mark.parametrize("page", [0, 1])
def test_matches_a_print_from_the_amiga(page):
    """The printer only has 8 colours, so blur away the dots before comparing."""
    blur = ImageFilter.BoxBlur(6)
    printed = Image.open(DATA / "printed" / f"harbour-{page + 1}-paintjet.png").convert("RGB")
    with Image.open(DATA / "harbour.pdraw") as image:
        image.seek(page)
        image.load(size=printed.size)
        difference = ImageChops.difference(image.filter(blur), printed.filter(blur)).convert("L")
    if page == 1:
        # Here the dashes along this edge are spaced differently from the PostScript ones.
        difference.paste(0, (630, 280, 1000, 460))
    assert ImageStat.Stat(difference).mean[0] < 3
    assert difference.getextrema()[1] < 60


def test_version_1_has_built_in_colours():
    """The hull's grey line and the sail's white aren't in the file's palette."""
    objects = parse("boat-1.0.pdraw").pages[0].objects
    assert (objects[2].line_colour, objects[3].fill_colour) == ((136, 136, 136), (255, 255, 255))


def test_version_1_in_german():
    """The bytes after the name's end keep the checksum right."""
    data = (DATA / "boat-1.0.pdraw").read_bytes()
    german = data.replace(b"White\0\0\0", b"Wei\xdf\0\x7f\x7e\0")
    assert german != data
    assert document.Document.parse(german).pages[0].objects[3].fill_colour == (255, 255, 255)


def test_versions_agree():
    """PDraw 2.0 saved the boat again with one colour changed."""
    first, second = (parse(f"boat-{version}.pdraw").pages[0].objects for version in ("1.0", "2.0"))
    assert [item.shape for item in first] == [item.shape for item in second]
    assert [item.dashes for item in first] == [item.dashes for item in second]
    assert (first[1].fill_colour, second[1].fill_colour) == ((255, 255, 0), (255, 221, 0))


def test_page_file_holds_the_same_page():
    page = parse("harbour.page")
    original = parse("harbour.pdraw").pages[0]
    assert len(page.pages) == 1
    assert page.pages[0].size == original.size
    for ours, theirs in zip(page.pages[0].objects, original.objects, strict=True):
        assert ours == theirs


def test_real_document_with_missing_files():
    document = parse("pictures.pdraw")
    assert document.bitmaps == 3
    links = [
        (link.kind, link.path, link.angle, *(round(edge / 76800, 2) for edge in link.bounds))
        for link in document.pages[1].missing
    ]
    # Checked by placing the pictures like this on what PDraw prints.
    assert links == [
        ("bitmap", "PDSys:picture.iff", 0, 2, 0.5, 4.13, 1.97),
        ("eps", "PDSys:picture.eps", 340, 3.85, 2.15, 4.87, 3.16),
        ("bitmap", "PDSys:picture2.iff", 30, 1.91, 1.28, 4.04, 2.75),
        ("bitmap", "PDSys:picture.iff", 0, 3, 2.5, 5.13, 3.97),
    ]
    with Image.open(DATA / "pictures.pdraw") as image:
        assert image.n_frames == 2
        assert "missing" not in image.info
        image.seek(1)
        missing = image.info["missing"]
        assert [(link["kind"], link["path"], link["angle"]) for link in missing] == [link[:3] for link in links]
        assert [tuple(round(edge, 2) for edge in link["box"]) for link in missing] == [link[3:] for link in links]
        assert len(image.getcolors()) > 1  # the rectangle is still drawn


def test_drawing_from_the_alpha_of_version_2():
    objects = parse("boat-2.0-alpha.pdraw").pages[0].objects
    assert [type(item.shape).__name__ for item in objects] == ["Bezier", "Bezier", "Ellipse", "Ellipse", "Grid"]
    with Image.open(DATA / "boat-2.0-alpha.pdraw") as image:
        assert (image.size, image.info["title"]) == ((612, 792), "boata")
        assert image.getpixel((100, 400)) == (0, 0, 255)  # the sea
        assert image.getpixel((250, 350)) == (255, 0, 0)  # the hull
        assert image.getpixel((432, 90)) == (255, 255, 0)  # the sun


def test_info():
    with Image.open(DATA / "boat-2.0.pdraw") as image:
        assert (image.format, image.n_frames, image.info["title"]) == ("PRODRAW", 1, "boat2")
        assert "missing" not in image.info
        assert "comment" not in image.info
    with Image.open(DATA / "pictures.pdraw") as image:
        assert image.info["comment"] == "Turned pictures"


@pytest.mark.parametrize("name", ["boat-1.0", "boat-2.0-alpha", "boat-2.0", "harbour"])
def test_dates(name):
    with Image.open(DATA / f"{name}.pdraw") as image:
        assert image.info["created"].date() == image.info["saved"].date() == datetime.date(2026, 12, 23)
        assert image.info["created"] < image.info["saved"]


def test_unset_dates_are_left_out():
    builder = Builder()
    builder.page()
    builder.page()
    builder.seal()
    with Image.open(io.BytesIO(builder.data)) as image:
        assert not {"created", "saved"} & set(image.info)


def test_pages_are_frames_and_missing_files_are_listed():
    builder = Builder(pages=2, bitmaps=1)
    builder.page()
    builder.page(objects=2)
    builder.box(document.HAS_BITMAP)
    builder.box(document.HAS_EPS)
    builder.chunk(b"PEPS", bytes(document.EPS_SIZE))
    builder.page(size=(153600, 76800))
    builder.chunk(b"PBMG", bytes(document.BITMAP_SIZE))
    builder.seal()
    parsed = document.Document.parse(builder.data)
    assert parsed.bitmaps == 1
    assert [link.kind for link in parsed.pages[0].missing] == ["bitmap", "eps"]
    with Image.open(io.BytesIO(builder.data)) as image:
        assert (image.n_frames, image.size) == (2, (72, 72))
        assert len(image.info["missing"]) == 2
        image.seek(1)
        assert image.size == (144, 72)
        assert "missing" not in image.info


@pytest.mark.parametrize("offset", [0x1D0, 0x800, -200, -1])
def test_damage_is_noticed(offset):
    data = bytearray((DATA / "boat-2.0.pdraw").read_bytes())
    data[offset] ^= 0x10
    with pytest.raises(clip.FormatError):
        document.Document.parse(bytes(data))


@pytest.mark.parametrize("size", [3, 50, 106, 2000, -1])
def test_truncation_is_noticed(size):
    with pytest.raises(clip.FormatError):
        document.Document.parse((DATA / "shapes.pdraw").read_bytes()[:size])


def test_other_versions_are_refused():
    data = b"\x08\x08\x09\x0d" + (DATA / "boat-2.0.pdraw").read_bytes()[4:]
    with pytest.raises(clip.FormatError, match="Not a"):
        document.Document.parse(data)
