"""Professional Draw (Amiga) image plugin for Pillow.

Import this module to register the format with Pillow::

    import pillow_prodraw
    from PIL import Image

    with Image.open("drawing.clips") as image:
        image.load(size=(640, 480))
"""

from pillow_prodraw.clip import Clip, ClipFile, FormatError
from pillow_prodraw.clip_image import ClipImageFile

__all__ = ["Clip", "ClipFile", "ClipImageFile", "FormatError"]
