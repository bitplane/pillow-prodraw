"""Reading and drawing documents."""

import io
import struct
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from pillow_prodraw import clip, document

DATA = Path(__file__).parent / "data"
SAMPLES = ["SailBoat", "HandFlyer", "Clown.pd", "Diner.logo", "TEXTBlend.folio", "shapes.pdraw"]


class Builder:
    """Makes a document from parts, starting with the settings of a sample."""

    def __init__(self, pages=1, bitmaps=0):
        sample = (DATA / "Clown.pd").read_bytes()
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
    ("name", "objects", "colours"),
    [
        ("SailBoat", 47, 19),
        ("HandFlyer", 261, 21),
        ("Clown.pd", 56, 16),
        ("Diner.logo", 28, 15),
        ("TEXTBlend.folio", 13, 15),
    ],
)
def test_samples_parse(name, objects, colours):
    parsed = parse(name)
    assert (parsed.title, parsed.author, len(parsed.colours)) == (name, "No Author", colours)
    assert [(page.size, len(page.objects)) for page in parsed.pages] == [((652800, 844800), objects)]


def test_text_keeps_its_characters():
    letters = [item.character for item in parse("Diner.logo").pages[0].objects if item.character]
    assert "".join(letters) == "DINERDINERCafé 50's"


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


@pytest.mark.parametrize("name", SAMPLES)
def test_matches_what_professional_draw_prints(name):
    printed = Image.open(DATA / "printed" / f"{name.split('.')[0]}.png").convert("RGB")
    with Image.open(DATA / name) as image:
        assert image.size == printed.size
        # Draw it bigger and shrink it, so that smoothing hardly matters.
        image.load(size=(printed.width * 3, printed.height * 3))
        difference = ImageChops.difference(image.reduce(3), printed).convert("L")
    if name == "SailBoat":
        # PDraw 3.03 prints version 1's "Grey 7%" as magenta, having renamed it "Grey 07%".
        difference.paste(0, (190, 507, 204, 521))
    difference = difference.histogram()
    assert sum(difference[40:]) < 0.0005 * printed.width * printed.height
    assert not any(difference[80:])


def test_version_1_has_built_in_colours():
    objects = parse("SailBoat").pages[0].objects
    assert {item.line_colour for item in objects} == {(0, 0, 0)}
    assert {(255, 255, 255), (68, 68, 68), (238, 238, 238)} <= {item.fill_colour for item in objects}


def test_page_file_holds_the_same_page():
    page = parse("Clown.page")
    original = parse("Clown.pd").pages[0]
    assert len(page.pages) == 1
    assert page.pages[0].size == original.size
    for ours, theirs in zip(page.pages[0].objects, original.objects, strict=True):
        ours.flags = theirs.flags  # an unknown one was set on saving
        assert ours == theirs


@pytest.mark.parametrize(("name", "missing", "bitmaps"), [("bitmap.pdraw", "bitmap", 1), ("eps.pdraw", "eps", 0)])
def test_real_documents_with_missing_files(name, missing, bitmaps):
    assert parse(name).bitmaps == bitmaps
    with Image.open(DATA / name) as image:
        assert image.n_frames == 2
        assert "missing" not in image.info
        image.seek(1)
        assert image.info["missing"] == [missing]
        assert image.convert("L").getextrema()[0] < 128  # the rectangle is still drawn


def test_info():
    with Image.open(DATA / "Clown.pd") as image:
        assert (image.format, image.n_frames, image.info["title"]) == ("PRODRAW", 1, "Clown.pd")
        assert "missing" not in image.info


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
    assert document.Document.parse(builder.data).bitmaps == 1
    with Image.open(io.BytesIO(builder.data)) as image:
        assert (image.n_frames, image.size) == (2, (72, 72))
        assert image.info["missing"] == ["bitmap", "eps"]
        image.seek(1)
        assert image.size == (144, 72)
        assert "missing" not in image.info


@pytest.mark.parametrize("offset", [0x1D0, 0x800, -200, -1])
def test_damage_is_noticed(offset):
    data = bytearray((DATA / "Clown.pd").read_bytes())
    data[offset] ^= 0x10
    with pytest.raises(clip.FormatError):
        document.Document.parse(bytes(data))


@pytest.mark.parametrize("size", [3, 50, 106, 2000, -1])
def test_truncation_is_noticed(size):
    with pytest.raises(clip.FormatError):
        document.Document.parse((DATA / "shapes.pdraw").read_bytes()[:size])


def test_other_versions_are_refused():
    data = b"\x08\x08\x09\x0d" + (DATA / "Clown.pd").read_bytes()[4:]
    with pytest.raises(clip.FormatError, match="Not a"):
        document.Document.parse(data)
