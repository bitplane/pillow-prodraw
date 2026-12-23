# Test data

All of this was made for these tests, by running or driving the original Amiga
programs. `sources/` has the scripts and the programs that made the parts.

| File | Kind | Made with |
|------|------|-----------|
| sunset.pdraw | V3.03 document | PDraw 3.03 running `sunset.rexx` |
| harbour.pdraw, harbour.page, harbour.clips | V3.03 document of 2 pages, the first page by itself, and both as clips | PDraw 3.03 running `harbour.rexx` |
| shapes.pdraw, shapes.clips | V3.03 document and the same objects as clips | PDraw 3.03 running `shapes.rexx` |
| pictures.pdraw | V3.03 document of 2 pages, the second using bitmaps and an EPS file that aren't here | PDraw 3.03 running `pictures.rexx` |
| boat-1.0.pdraw, boat-1.0.clips | V1.0 document and clips | PDraw 1.0, by hand with its own tools |
| boat-2.0.pdraw, boat-2.0.clips | V2.0 document and clips | PDraw 2.0, from the 1.0 one with the sun in a colour of its own |
| boat-2.0-alpha.pdraw | drawing by an alpha of 2.0 | that alpha, by hand |
| Blocks.pdfont | font of 7 characters, used in harbour | `make_font.py`; PDraw 3.03 loads it |
| traced.clip | clip with SCLF and no boxes, of white outlines | Trace 2.01, from `picture.iff` by `make_pictures.py` |
| traced-resaved.clip | the same | loaded and saved by PDraw 3.03 |

`printed/` holds what PDraw 3.03 prints for each page: its colour PostScript,
drawn by Ghostscript at 1152 DPI with `-dUseFastColor=true` and shrunk 16 times.

The `-paintjet` ones are what its own printer output looks like: PDraw 3.03 on an
emulated Amiga with the HP PaintJet driver, at 180 DPI in 8 colours, caught on the
serial port.
