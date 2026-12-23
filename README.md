# pillow-prodraw

A [Pillow](https://pillow.readthedocs.io/) plugin that opens clip files from
Professional Draw, Gold Disk's vector drawing program for the Amiga.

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

Leave out `load()` to draw at 72 DPI, or use `load(dpi=300)`. A file can hold
several clips. Each is a frame, with its name in `image.info["name"]`.

Clips are drawn as Professional Draw prints them, on white paper. Colours are
the file's RGB ones, not its CMYK separations.

Documents (`Professional Draw V2.0`, `V3.03`) can't be opened yet, and there's
no saving, as the format holds shapes and not pixels.

What's known about the format is in [docs/format.md](docs/format.md).
