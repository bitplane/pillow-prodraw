"""Professional Draw (Amiga) image plugin for Pillow.

Import this module to register the format with Pillow::

    import pillow_prodraw
    from PIL import Image

    with Image.open("drawing.clips") as image:
        image.load(size=(640, 480))
"""

from pillow_prodraw.clip import Clip, ClipFile, FormatError
from pillow_prodraw.document import Document, LinkedFile, Page
from pillow_prodraw.image import ProDrawImageFile

__all__ = ["Clip", "ClipFile", "Document", "FormatError", "LinkedFile", "Page", "ProDrawImageFile"]
