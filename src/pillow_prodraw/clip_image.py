"""Pillow's entry point for Professional Draw clip files."""

import math

from PIL import Image, ImageFile

from pillow_prodraw import clip, render

DEFAULT_DPI = 72


class ClipImageFile(ImageFile.ImageFile):
    """A clip file, with one frame for each clip in it."""

    format = "PRODRAW"
    format_description = "Professional Draw clips"

    def _open(self):
        try:
            self._clips = clip.ClipFile.parse(self.fp.read()).clips
        except clip.FormatError as error:
            raise SyntaxError(str(error)) from error
        self._mode = "RGB"
        self.n_frames = len(self._clips)
        self.is_animated = self.n_frames > 1
        self._frame = None
        self._show(0)

    def _show(self, frame):
        self._bounds = render.measure(self._clips[frame]) or (0, 0, 1, 1)
        self._im = None
        self._frame = frame
        self._size = self._size_at((DEFAULT_DPI, DEFAULT_DPI))
        self.info["dpi"] = (DEFAULT_DPI, DEFAULT_DPI)
        self.info["name"] = self._clips[frame].name

    def _size_at(self, dpi):
        left, top, right, bottom = self._bounds
        return tuple(
            max(1, math.ceil(extent * density / clip.UNITS_PER_INCH))
            for extent, density in zip((right - left, bottom - top), dpi, strict=True)
        )

    def seek(self, frame):
        if frame == self._frame:
            return
        if not 0 <= frame < self.n_frames:
            raise EOFError("No more clips in file")
        self._show(frame)

    def tell(self):
        return self._frame

    def load(self, *, size=None, dpi=None):
        """Draw the current clip, at 72 DPI unless given a size in pixels or a DPI."""
        if size is not None and dpi is not None:
            raise ValueError("Specify size or dpi, not both")
        if self._im is not None and size is None and dpi is None:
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
        self._im = render.render(self._clips[self._frame], self._bounds, target).im
        self._size = target
        if dpi is not None:
            self.info["dpi"] = dpi
        elif size is not None:
            self.info.pop("dpi", None)
        return Image.Image.load(self)


# There's deliberately no save handler: the format holds shapes, not pixels.
Image.register_open(ClipImageFile.format, ClipImageFile, clip.accepts)
Image.register_extensions(ClipImageFile.format, [".clips", ".clp"])
