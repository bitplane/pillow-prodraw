# pillow-prodraw

A [Pillow](https://pillow.readthedocs.io/) plugin that opens documents and
clips from Professional Draw, Gold Disk's vector drawing program for the Amiga.

```bash
pip install pillow-prodraw
```

```python
import pillow_prodraw  # registers the format
from PIL import Image

with Image.open("drawing.clips") as image:
    image.load(size=(640, 480))
    image.save("drawing.png")
```

Leave out `load()` to draw at 72 DPI, or use `load(dpi=300)`. Each page of
a document is a frame, and so is each clip in a clip file, with its name in
`image.info["name"]`.

Everything is drawn as Professional Draw prints them, on white paper. Colours are
the file's RGB ones, not its CMYK separations.

Documents from versions 2 and 3 can be read, but not version 1. Bitmaps and EPS
drawings are kept in files of their own, so they aren't drawn; a page that uses
them has their kinds in `image.info["missing"]`.

There's no saving, as the format holds shapes and not pixels.

What's known about the format is in [docs/format.md](docs/format.md).
