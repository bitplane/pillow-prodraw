"""Reading clip files."""

import io
import struct
from pathlib import Path

import pytest
from PIL import Image

from pillow_prodraw import clip

DATA = Path(__file__).parent / "data"
SAMPLES = ["harbour.clips", "shapes.clips", "boat-1.0.clips", "boat-2.0.clips", "traced.clip"]


def chunk(tag, data=b""):
    return tag + struct.pack(">I", len(data)) + data


def clip_file(*objects):
    """A clip file with a black and red palette, holding objects as raw bytes."""
    body = b""
    for name, rgb in ((b"Black\0", (0, 0, 0)), (b"Red\0", (15, 0, 0))):
        body += chunk(b"COLR") + chunk(b"CNAM", name) + chunk(b"SRGB", struct.pack(">4H", *rgb, 0))
    box = struct.pack(">4i", 0, 0, 1, 1)
    body += chunk(b"CFIN") + chunk(b"CLIP") + chunk(b"CLNM", b"Test\0\0") + chunk(b"VBOX", box) + chunk(b"DBOX", box)
    body += b"".join(objects) + chunk(b"OFIN") + chunk(b"CLFN")
    return b"PDPF" + struct.pack(">I", len(body) + 8) + body


def raw_object(kind, data, bounds, *, flags=0x1834, line=(0, 0, 0), fill=(1, 1), extra=b""):
    box = struct.pack(">4i", *bounds)
    index, style, width = line
    return (
        chunk(b"OBJ ", kind)
        + chunk(b"VBOX", box)
        + chunk(b"DBOX", box)
        + chunk(b"OFLG", struct.pack(">I", flags))
        + chunk(b"LINE", struct.pack(">HBBi", index, style, 0, width))
        + chunk(b"FILL", struct.pack(">HH", *fill))
        + extra
        + chunk(b"DATA", data)
        + chunk(b"OEND")
    )


def polygon(*points):
    knots = b"".join(struct.pack(">6i", *point * 3) for point in (*points, points[0]))
    return struct.pack(">H", len(points) + 1) + knots


@pytest.mark.parametrize("name", SAMPLES)
def test_samples_parse(name):
    parsed = clip.ClipFile.parse((DATA / name).read_bytes())
    assert all(item.objects for item in parsed.clips)


def test_names_and_colours():
    parsed = clip.ClipFile.parse((DATA / "harbour.clips").read_bytes())
    assert [item.name for item in parsed.clips] == ["Harbour", "New things"]
    assert parsed.colours["Yellow"] == (255, 255, 0)
    assert parsed.colours["Grey 47%"] == (119, 119, 119)


@pytest.mark.parametrize("name", SAMPLES)
def test_dbox_is_the_size_of_the_geometry(name):
    for item in clip.ClipFile.parse((DATA / name).read_bytes()).clips:
        for each in item.objects:
            if isinstance(each.shape, clip.Bezier) and each.character != " ":
                across, down = zip(*(point for knot in each.shape.knots for point in knot), strict=True)
                left, top, right, bottom = each.bounds
                # The rectangle tool leaves room for half the line all round.
                margin = min(across)
                assert margin in (0, 134)
                assert min(down) == margin
                assert (max(across), max(down)) == (right - left - margin, bottom - top - margin)


def test_letters_keep_their_characters():
    clips = clip.ClipFile.parse((DATA / "harbour.clips").read_bytes()).clips
    letters = ["".join(item.character for item in each.objects if item.character) for each in clips]
    assert letters == ["PAD Oig", "ADO"]


def test_inline_colour_replaces_palette_index():
    inline = chunk(b"GCOL", bytes((0, 15, 0, 0)) + bytes(10))
    gradient = chunk(b"GRAD", struct.pack(">HHHhhi", 0xFFFF, 2, 16, 500, -1000, 7854))
    data = clip_file(raw_object(b"BEZ4", polygon((0, 0), (9, 0), (9, 9)), (0, 0, 9, 9), extra=inline + gradient))
    parsed = clip.ClipFile.parse(data).clips[0].objects[0].gradient
    assert parsed.colour == (0, 255, 0)
    assert parsed.centre == (0.5, -1)
    assert parsed.angle == pytest.approx(45, abs=0.01)


@pytest.mark.parametrize("name", ["boat-1.0.clips", "traced.clip"])
def test_every_truncation_is_reported(name):
    data = (DATA / name).read_bytes()
    for length in range(len(data) - 7):
        with pytest.raises(clip.FormatError):
            clip.ClipFile.parse(data[:length])


def test_missing_palette_entry_is_black():
    data = clip_file(raw_object(b"BEZ4", polygon((0, 0), (9, 0), (9, 9)), (0, 0, 9, 9), fill=(7, 1)))
    assert clip.ClipFile.parse(data).clips[0].objects[0].fill_colour == (0, 0, 0)


def test_scale_matches_what_professional_draw_makes_of_it():
    """Trace leaves out the boxes and says how many units it uses per inch."""
    ours = clip.ClipFile.parse((DATA / "traced.clip").read_bytes()).clips[0]
    theirs = clip.ClipFile.parse((DATA / "traced-resaved.clip").read_bytes()).clips[0]
    assert (ours.name, len(ours.objects)) == (theirs.name, 4)
    for a, b in zip(ours.objects, theirs.objects, strict=True):
        assert a.bounds == pytest.approx(b.bounds, abs=1)
        for knot, other in zip(a.shape.knots, b.shape.knots, strict=True):
            for point, expected in zip(knot, other, strict=True):
                assert point == pytest.approx(expected, abs=1)


def test_chunks_can_be_unknown_or_in_another_order():
    data = clip_file(raw_object(b"BEZ4", polygon((0, 0), (9, 0), (9, 9)), (0, 0, 9, 9)))
    flags = chunk(b"OFLG", struct.pack(">I", 0x1834))
    moved = data.replace(flags, b"").replace(chunk(b"OEND"), chunk(b"WHAT", b"12") + flags + chunk(b"OEND"))
    assert clip.ClipFile.parse(moved) == clip.ClipFile.parse(data)


@pytest.mark.parametrize(
    ("kind", "data", "bounds"),
    [
        (b"CIRC", struct.pack(">7i", 100, 50, 40, 20, 15708, 0, 0), (80, 10, 120, 90)),
        (b"GRID", struct.pack(">8i2H", 10, 20, 50, 20, 50, 70, 10, 70, 2, 2), (10, 20, 50, 70)),
        (b"BEZ4", struct.pack(">H", 0), (0, 0, 0, 0)),
    ],
)
def test_missing_boxes_are_worked_out(kind, data, bounds):
    raw = chunk(b"OBJ ", kind) + chunk(b"DATA", data) + chunk(b"OEND")
    found = clip.ClipFile.parse(clip_file(raw)).clips[0].objects[0]
    assert found.bounds == pytest.approx(bounds, abs=0.01)
    if kind == b"GRID":
        assert found.shape.corners[0] == (0, 0)


def test_ends_of_a_closed_path_share_their_handles():
    knots = [((0, 0), (1, 1), (2, 2)), ((9, 0), (9, 0), (9, 0)), ((0, 0), (3, 3), (4, 4))]
    raw = struct.pack(">H", 3) + b"".join(struct.pack(">2i", *point) for knot in knots for point in knot)
    found = clip.ClipFile.parse(clip_file(raw_object(b"BEZ4", raw, (0, 0, 9, 9)))).clips[0].objects[0]
    assert found.shape.knots[0] == ((0, 0), (3, 3), (2, 2))
    assert found.shape.knots[-1] == ((0, 0), (3, 3), (2, 2))


def test_unknown_object_draws_nothing():
    data = clip_file(raw_object(b"OBJ ", b"", (0, 0, 76800, 76800)))
    assert len(clip.ClipFile.parse(data).clips[0].objects) == 1
    with Image.open(io.BytesIO(data)) as image:
        assert image.convert("L").getextrema() == (255, 255)


def test_bad_scale_is_refused():
    data = clip_file().replace(chunk(b"CLIP"), chunk(b"CLIP") + chunk(b"SCLF", bytes(8)))
    with pytest.raises(clip.FormatError, match="scale"):
        clip.ClipFile.parse(data)


def test_font_character_without_a_width():
    data = (DATA / "Blocks.pdfont").read_bytes()
    with Image.open(io.BytesIO(data.replace(b"VBOX", b"XXXX", 1))) as image:
        for frame in range(image.n_frames):
            image.seek(frame)
            image.load()


def test_font():
    with Image.open(DATA / "Blocks.pdfont") as image:
        sizes = {}
        for frame in range(image.n_frames):
            image.seek(frame)
            sizes[image.info["name"]] = image.size
            assert image.convert("L").getextrema()[0] == (255 if image.info["name"] == " " else 0)
        assert list(sizes) == [" ", "A", "D", "O", "P", "g", "i"]
        assert len({height for _, height in sizes.values()}) == 1
        assert sizes["A"][0] == 50  # 2800 / 4080 of 72 points


def test_version_1_leaves_out_unused_dashes():
    first, second = (clip.ClipFile.parse((DATA / f"boat-{version}.clips").read_bytes()) for version in ("1.0", "2.0"))
    assert [item.dashes for item in first.clips[0].objects] == [[]] * 5 + [[8533, 8533, 0, 0, 0, 0]]
    assert second.clips[0].objects[5].dashes == first.clips[0].objects[5].dashes
