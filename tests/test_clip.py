"""Reading clip files."""

import struct
from pathlib import Path

import pytest

from pillow_prodraw import clip

DATA = Path(__file__).parent / "data"
SAMPLES = ["Birds", "Christmas", "RibbonBorder", "Tennis", "MUS.clips", "Logo.clips", "avery.clp", "shapes.clips"]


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
    parsed = clip.ClipFile.parse((DATA / "Tennis").read_bytes())
    assert [item.name for item in parsed.clips] == ["TennisBall", "TennisCourt"]
    assert parsed.colours["Yellow"] == (255, 255, 0)
    assert parsed.colours["Grey 47%"] == (136, 136, 136)


@pytest.mark.parametrize("name", SAMPLES)
def test_dbox_is_the_size_of_the_geometry(name):
    for item in clip.ClipFile.parse((DATA / name).read_bytes()).clips:
        for each in item.objects:
            if isinstance(each.shape, clip.Bezier):
                points = [point for knot in each.shape.knots for point in knot]
                left, top, right, bottom = each.bounds
                assert (max(x for x, _ in points), max(y for _, y in points)) == (right - left, bottom - top)


def test_letters_keep_their_characters():
    logo = clip.ClipFile.parse((DATA / "Logo.clips").read_bytes()).clips[0]
    characters = [item.character for item in logo.objects if item.character]
    assert "".join(sorted(characters)) == "EIIIIIILLLLLTVVVV\xae"


def test_inline_colour_replaces_palette_index():
    inline = chunk(b"GCOL", bytes((0, 15, 0, 0)) + bytes(10))
    gradient = chunk(b"GRAD", struct.pack(">HHHhhi", 0xFFFF, 2, 16, 500, -1000, 7854))
    data = clip_file(raw_object(b"BEZ4", polygon((0, 0), (9, 0), (9, 9)), (0, 0, 9, 9), extra=inline + gradient))
    parsed = clip.ClipFile.parse(data).clips[0].objects[0].gradient
    assert parsed.colour == (0, 255, 0)
    assert parsed.centre == (0.5, -1)
    assert parsed.angle == pytest.approx(45, abs=0.01)


@pytest.mark.parametrize("name", ["RibbonBorder", "Tennis"])
def test_every_truncation_is_reported(name):
    data = (DATA / name).read_bytes()
    for length in range(len(data) - 7):
        with pytest.raises(clip.FormatError):
            clip.ClipFile.parse(data[:length])


def test_missing_palette_entry_is_reported():
    data = clip_file(raw_object(b"BEZ4", polygon((0, 0), (9, 0), (9, 9)), (0, 0, 9, 9), fill=(7, 1)))
    with pytest.raises(clip.FormatError, match="palette"):
        clip.ClipFile.parse(data)
