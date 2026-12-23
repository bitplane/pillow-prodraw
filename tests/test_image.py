"""Drawing clips through Pillow."""

import io
import itertools
import struct
from pathlib import Path

import pytest
from PIL import Image

import pillow_prodraw  # noqa: F401
from pillow_prodraw import clip, render
from tests.test_clip import SAMPLES, chunk, clip_file, polygon, raw_object

DATA = Path(__file__).parent / "data"
INCH = 76800
BLACK, RED, WHITE = (0, 0, 0), (255, 0, 0), (255, 255, 255)
SQUARE = polygon((0, 0), (INCH, 0), (INCH, INCH), (0, INCH))
BOX = (0, 0, INCH, INCH)


def draw(*objects, size=(100, 100)):
    image = Image.open(io.BytesIO(clip_file(*objects)))
    image.load(size=size)
    return image


@pytest.mark.parametrize("name", [name for name in SAMPLES if name != "traced.clip"])  # that one is white outlines
def test_samples_draw(name):
    with Image.open(DATA / name) as image:
        assert image.format == "PRODRAW"
        for frame in range(image.n_frames):
            image.seek(frame)
            assert len(image.getcolors(1 << 24)) > 1


def test_frames_are_clips():
    with Image.open(DATA / "harbour.clips") as image:
        assert (image.n_frames, image.tell(), image.info["name"]) == (2, 0, "Harbour")
        harbour = image.copy()
        image.seek(1)
        assert image.info["name"] == "New things"
        assert image.size != harbour.size
        with pytest.raises(EOFError):
            image.seek(2)
        image.seek(0)
        assert image.tobytes() == harbour.tobytes()


def test_harbour_colours():
    with Image.open(DATA / "harbour.clips") as image:
        assert image.size == (433, 288)
        assert image.getpixel((353, 58)) == (255, 255, 0)  # the sun
        assert image.getpixel((200, 10)) == (0, 255, 255)  # the sky
        assert image.getpixel((10, 280)) == (0, 0, 255)  # the sea


def test_inch_is_dpi_pixels():
    image = Image.open(io.BytesIO(clip_file(raw_object(b"BEZ4", SQUARE, BOX))))
    assert image.size == (72, 72)
    image.load(dpi=300)
    assert (image.size, image.info["dpi"]) == ((300, 300), (300, 300))


@pytest.mark.parametrize("options", [{"size": (0, 5)}, {"size": (5,)}, {"dpi": -1}, {"size": (5, 5), "dpi": 72}])
def test_bad_options(options):
    with Image.open(DATA / "harbour.clips") as image, pytest.raises(ValueError):
        image.load(**options)


def test_big_drawings_match_across_bands(monkeypatch):
    whole = draw(raw_object(b"BEZ4", SQUARE, BOX, line=(0, 0, INCH // 10)))
    monkeypatch.setattr("pillow_prodraw.render.BAND_PIXELS", 100 * 16 * 7)
    banded = draw(raw_object(b"BEZ4", SQUARE, BOX, line=(0, 0, INCH // 10)))
    assert whole.tobytes() == banded.tobytes()


def test_compound_contours_cut_holes():
    hole = polygon((0, 0), (INCH // 2, 0), (INCH // 2, INCH // 2), (0, INCH // 2))
    inner = (INCH // 4, INCH // 4, INCH * 3 // 4, INCH * 3 // 4)
    image = draw(
        raw_object(b"BEZ4", SQUARE, BOX, flags=0x23834),
        raw_object(b"BEZ4", hole, inner, flags=0x21C34, fill=(0, 1)),
    )
    assert image.getpixel((10, 10)) == RED
    assert image.getpixel((50, 50)) == WHITE


def test_no_line_without_a_width():
    assert len(draw(raw_object(b"BEZ4", SQUARE, BOX)).getcolors()) == 1


def test_linear_gradient_runs_left_to_right():
    gradient = chunk(b"GRAD", struct.pack(">HHHhhi", 0, 2, 256, 0, 0, 0))
    image = draw(raw_object(b"BEZ4", SQUARE, BOX, extra=gradient))
    reds = [image.getpixel((x, 50))[0] for x in (1, 25, 50, 75, 98)]
    assert reds == sorted(reds, reverse=True)
    assert reds[0] > 245
    assert reds[-1] < 10
    assert image.getpixel((25, 5)) == image.getpixel((25, 95))


def test_linear_gradient_at_ninety_degrees_runs_up():
    gradient = chunk(b"GRAD", struct.pack(">HHHhhi", 0, 2, 256, 0, 0, 15708))
    image = draw(raw_object(b"BEZ4", SQUARE, BOX, extra=gradient))
    assert image.getpixel((50, 98))[0] > 245
    assert image.getpixel((50, 1))[0] < 10


def test_radial_gradient_ends_at_its_centre():
    gradient = chunk(b"GRAD", struct.pack(">HHHhhi", 0, 1, 256, 500, -500, 0))
    image = draw(raw_object(b"BEZ4", SQUARE, BOX, extra=gradient))
    assert image.getpixel((75, 25))[0] < 10
    assert image.getpixel((1, 98))[0] > 245


def test_grid_lines():
    corners = struct.pack(">8i2H", 0, 0, INCH, 0, INCH, INCH, 0, INCH, 3, 5)
    image = draw(raw_object(b"GRID", corners, BOX, line=(0, 0, INCH // 50)))
    across = [image.getpixel((x, 40)) for x in range(3, 97)]
    down = [image.getpixel((40, y)) for y in range(3, 97)]
    assert sum(a != BLACK and b == BLACK for a, b in itertools.pairwise(across)) == 3
    assert sum(a != BLACK and b == BLACK for a, b in itertools.pairwise(down)) == 1


def test_dashes_leave_gaps():
    line = struct.pack(">HBBi6i", 0, 0, 0, INCH // 10, INCH // 5, INCH // 5, 0, 0, 0, 0)
    knots = struct.pack(">H", 2) + struct.pack(">6i", *(0, 0) * 3) + struct.pack(">6i", *(INCH, 0) * 3)
    plain = raw_object(b"BEZ4", knots, (0, 0, INCH, 0), flags=0x1824, line=(0, 0, INCH // 10), fill=(0, 0))
    short = chunk(b"LINE", struct.pack(">HBBi", 0, 0, 0, INCH // 10))
    assert short in plain
    image = draw(plain.replace(short, chunk(b"LINE", line)), size=(100, 10))
    assert [image.getpixel((x, 5)) for x in (10, 30, 50, 70, 90)] == [BLACK, WHITE, BLACK, WHITE, BLACK]


def test_endless_dashes_are_a_solid_line():
    """A damaged length could otherwise take hours to draw."""
    far = 2**31 - 1
    line = struct.pack(">HBBi6i", 0, 0, 0, far // 10, 1, 1, 0, 0, 0, 0)
    knots = struct.pack(">H", 2) + struct.pack(">6i", *(0, 0) * 3) + struct.pack(">6i", *(far, 0) * 3)
    plain = raw_object(b"BEZ4", knots, (0, 0, far, 0), flags=0x1824, line=(0, 0, far // 10), fill=(0, 0))
    short = chunk(b"LINE", struct.pack(">HBBi", 0, 0, 0, far // 10))
    data = clip_file(plain.replace(short, chunk(b"LINE", line)))
    drawing = clip.ClipFile.parse(data).clips[0].objects
    image = render.render(drawing, (0, -far // 20, far, far // 20), (100, 10))
    assert image.getcolors() == [(1000, BLACK)]


def test_truncated_file_is_not_an_image():
    data = (DATA / "harbour.clips").read_bytes()[:-20]
    with pytest.raises(Image.UnidentifiedImageError):
        Image.open(io.BytesIO(data))


@pytest.mark.parametrize("name", ["out.clips", "out.clp"])
def test_saving_is_refused_and_leaves_files_alone(tmp_path, name):
    target = tmp_path / name
    target.write_bytes(b"precious")
    with pytest.raises(KeyError):
        Image.new("RGB", (4, 4)).save(target)
    assert target.read_bytes() == b"precious"
