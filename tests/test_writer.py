"""Tests writing clip files. PDraw 3.03 loaded and saved the ones made from these documents unchanged."""

import struct
from dataclasses import replace
from pathlib import Path

import pytest

from pillow_prodraw import Clip, ClipFile, Document

DATA = Path(__file__).parent / "data"


def chunks(data):
    offset = 8
    while offset < len(data):
        tag, length = struct.unpack_from(">4sI", data, offset)
        yield tag, data[offset + 8 : offset + 8 + length]
        offset += 8 + length


@pytest.mark.parametrize("name", ["shapes.clips", "boat-2.0.clips"])
def test_matches_what_professional_draw_wrote(name):
    original = (DATA / name).read_bytes()
    written = ClipFile.parse(original).to_bytes()
    assert written[:8] == original[:8]
    # The colour flags and exact separations aren't kept, and VBOX is written with the handles in it.
    ignored = (b"CFLG", b"PYMC", b"YMCK", b"VBOX")
    ours, theirs = (
        [(tag, b"" if tag in ignored else data) for tag, data in chunks(each)] for each in (written, original)
    )
    assert ours == theirs


def test_colours_held_in_objects_are_kept():
    """PDraw writes unnamed colours in the objects that use them. We add them to the palette."""
    original = (DATA / "harbour.clips").read_bytes()
    assert all(tag in original for tag in (b"LCOL", b"FCOL", b"GCOL"))
    file = ClipFile.parse(original)
    assert ClipFile.parse(file.to_bytes()).clips == file.clips


@pytest.mark.parametrize("name", ["harbour.pdraw", "boat-1.0.pdraw", "boat-2.0-alpha.pdraw", "boat-2.0.pdraw"])
def test_page_can_be_written_as_a_clip(name):
    document = Document.parse((DATA / name).read_bytes())
    objects = document.pages[0].objects
    clip = ClipFile.parse(ClipFile(document.colours, [Clip("Page", objects)]).to_bytes()).clips[0]
    left, top = min(item.bounds[0] for item in objects), min(item.bounds[1] for item in objects)
    assert clip.name == "Page"
    for ours, theirs in zip(clip.objects, objects, strict=True):
        assert ours.shape == theirs.shape
        assert ours.bounds == (
            theirs.bounds[0] - left,
            theirs.bounds[1] - top,
            theirs.bounds[2] - left,
            theirs.bounds[3] - top,
        )
        assert (ours.line_colour, ours.fill_colour, ours.fill) == (theirs.line_colour, theirs.fill_colour, theirs.fill)
        assert (ours.gradient is None) == (theirs.gradient is None)


def test_new_colours_join_the_palette():
    file = ClipFile.parse((DATA / "shapes.clips").read_bytes())
    file.clips[0].objects[0] = replace(file.clips[0].objects[0], line_colour=(17, 34, 250))
    again = ClipFile.parse(file.to_bytes())
    assert again.colours["r01g02b15"] == (17, 34, 255)
    assert again.clips[0].objects[0].line_colour == (17, 34, 255)


def test_empty_clip():
    assert ClipFile.parse(ClipFile({}, [Clip("Nothing", [])]).to_bytes()) == ClipFile({}, [Clip("Nothing", [])])
