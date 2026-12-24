"""Pillow's entry point for Professional Draw files."""

import math

from PIL import Image, ImageFile

from pillow_prodraw import clip, document, render

DEFAULT_DPI = 72
FONT_UNITS_PER_INCH = 4080  # draws characters at 72 point


class ProDrawImageFile(ImageFile.ImageFile):
    """A clip file, font or document, with a frame for each clip, character or page."""

    format = "PRODRAW"
    format_description = "Professional Draw"

    def _open(self):
        data = self.fp.read()
        self._units = clip.UNITS_PER_INCH
        try:
            if clip.accepts(data):
                self._frames = clip.ClipFile.parse(data).clips
                if self._frames[0].width is not None:
                    self._units = FONT_UNITS_PER_INCH
                    boxes = [render.measure(frame.objects) for frame in self._frames]
                    # Every character gets the same height, so that baselines line up.
                    self._font_height = [
                        edge([box[side] for box in boxes if box], default=side // 3)
                        for edge, side in ((min, 1), (max, 3))
                    ]
            else:
                drawing = document.Document.parse(data)
                self._frames = drawing.pages
                self.info.update(title=drawing.title, author=drawing.author)
                for key in ("comment", "created", "saved"):
                    if value := getattr(drawing, key):
                        self.info[key] = value
        except clip.FormatError as error:
            raise SyntaxError(str(error)) from error
        self._mode = "RGB"
        self.n_frames = len(self._frames)
        self.is_animated = self.n_frames > 1
        self._frame = None
        self._show(0)

    def _show(self, number):
        frame = self._frames[number]
        if isinstance(frame, clip.Clip):
            self._bounds = render.measure(frame.objects)
            if frame.width is not None:
                left, _, right, _ = self._bounds or (0, 0, 0, 0)
                top, bottom = self._font_height
                self._bounds = (min(0, left), top, max(frame.width, right), bottom)
            self._bounds = self._bounds or (0, 0, 1, 1)
            self.info["name"] = frame.name
        else:
            self._bounds = (0, 0, *frame.size)
            # Bitmaps and EPS drawings are in files of their own.
            self.info.pop("missing", None)
            if frame.missing:
                self.info["missing"] = [
                    {
                        "path": link.path,
                        "kind": link.kind,
                        "box": tuple(edge / clip.UNITS_PER_INCH for edge in link.bounds),
                        "angle": link.angle,
                    }
                    for link in frame.missing
                ]
        self._drawn = False
        self._frame = number
        self._size = self._size_at((DEFAULT_DPI, DEFAULT_DPI))
        self.info["dpi"] = (DEFAULT_DPI, DEFAULT_DPI)

    def _size_at(self, dpi):
        left, top, right, bottom = self._bounds
        return tuple(
            max(1, math.ceil(extent * density / self._units))
            for extent, density in zip((right - left, bottom - top), dpi, strict=True)
        )

    def seek(self, frame):
        if frame == self._frame:
            return
        if not 0 <= frame < self.n_frames:
            raise EOFError("No more clips or pages in file")
        self._show(frame)

    def tell(self):
        return self._frame

    def load(self, *, size=None, dpi=None):
        """Draw the current frame, at 72 DPI unless given a size in pixels or a DPI."""
        if size is not None and dpi is not None:
            raise ValueError("Specify size or dpi, not both")
        if self._drawn and size is None and dpi is None:
            return Image.Image.load(self)
        target = self._size if size is None else tuple(size)
        if dpi is not None:
            dpi = tuple(dpi) if isinstance(dpi, (tuple, list)) else (dpi, dpi)
            if len(dpi) != 2 or any(not math.isfinite(value) or value <= 0 for value in dpi):
                raise ValueError("DPI must be one or two positive numbers")
            target = self._size_at(dpi)
        if len(target) != 2 or any(not isinstance(value, int) or value <= 0 for value in target):
            raise ValueError("Size must be two positive integers")
        Image._decompression_bomb_check(target)
        self.im = render.render(self._frames[self._frame].objects, self._bounds, target).im
        self._drawn = True
        self._size = target
        if dpi is not None:
            self.info["dpi"] = dpi
        elif size is not None:
            self.info.pop("dpi", None)
        return Image.Image.load(self)


def accepts(prefix):
    return clip.accepts(prefix) or document.accepts(prefix)


# There's deliberately no save handler: the format holds shapes, not pixels.
Image.register_open(ProDrawImageFile.format, ProDrawImageFile, accepts)
Image.register_extensions(ProDrawImageFile.format, [".clips", ".clp", ".pdraw", ".pdfont"])
