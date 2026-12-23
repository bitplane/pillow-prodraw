# Professional Draw format notes

Big-endian. Lengths are signed longs, 76800 to the inch, with y pointing down.
Angles are radians times 10000. Anything marked **?** is a guess.

This was worked out from sample files and from the code in PDraw 3.03 (511184
bytes, from [Aminet](https://aminet.net/package/gfx/edit/PDRAW3-303)). Offsets
are into that file: 0x6f4cc writes a clip object, 0x39552 prints an object and
0x51dd6 prints a gradient. `pdpsprlg` is the PostScript prologue it sends.

## Clip files

`PDPF`, u32 file size, then chunks of tag, u32 length, data. Group markers have
length 0. A file is a palette followed by any number of named drawings:

    (COLR CNAM SRGB PYMC [YMCK] CFLG CSCR [FSCR])*  CFIN
    (CLIP CLNM VBOX DBOX  object*  OFIN)*           CLFN

    object: OBJ VBOX DBOX OFLG [LCOL] LINE [FCOL] FILL [[GCOL] GRAD] [STXT] DATA OEND

| Tag  | Data |
|------|------|
| CNAM | colour name, NUL terminated, padded to even |
| SRGB | 4 u16: R, G, B in 0-15, then 0 |
| PYMC | 4 u16: Y, M, C, K in 0-1023 |
| YMCK | as PYMC, with black separated out; 3.x only |
| CFLG | u16 flags **?** |
| CSCR | u16 halftone angle, u16 density |
| FSCR | the same as two Motorola FFP floats; 3.x only |
| VBOX | x0, y0, x1, y1 of what can be seen, roughly |
| DBOX | the same for the geometry including handles; DATA is relative to x0, y0 |
| OBJ  | `BEZ4`, `CIRC` or `GRID` |
| OFLG | u32 flags, below |
| LINE | u16 colour index, u8 style, u8 junk, u32 width, then in 3.x 3 pairs of dash and gap lengths, ended by a 0 dash |
| FILL | u16 colour index, u16 0 = none, 1 = solid or gradient |
| GRAD | u16 end colour, u16 1 = radial, 2 = linear, u16 steps, s16 centre x, y as -1000 to 1000 across DBOX, u32 angle |
| STXT | baseline start and end points, character code, one more byte **?** |
| LCOL, FCOL, GCOL | 14 bytes, a colour not in the palette: u8 R, G, B in 0-15, B again, 5 u16 of separations **?** |

DATA for each kind of object:

- `BEZ4`: u16 count, then per knot three points: knot, incoming handle,
  outgoing handle. Closed paths repeat the first knot.
- `CIRC`: 7 longs: centre x, y, radius x, y, clockwise rotation, then the start
  and end of an arc. Printing ignores the arc.
- `GRID`: 4 corner points in order around the edge, then two u16 line counts,
  each including both edges: lines along the first side, then across it

Flags:

| Bit | Meaning |
|-----|---------|
| 0x10 | closed path |
| 0x20000, 0x8000 | one contour of a compound shape, such as a letter |
| 0x2000 | first contour |
| 0x400 | last contour |

Line styles are 0 mitred, 1 round joins and caps, 2 bevelled, 3 each segment
stroked by itself.

## Printing

- Fills are even-odd. A compound shape is one path, painted with its first
  contour's fill and line.
- A width of 0 means no line.
- Gradients are at most 256 flat steps. Linear ones start at the left, or at the
  bottom for 90 degrees. Radial ones start at the furthest corner of DBOX. Both
  start with the FILL colour.

The junk byte in LINE is a bug: the writer copies two bytes from a one byte
field, so it picks up the top byte of the width.

## Documents

A header with `Professional Draw V2.0` or `V3.03` at offset 4, then chunks that
are copies of the program's structs, including stale pointers: `PENV` settings,
`PDOC` title and author, `PPAG` page, `PBOX` object, `PSGR` its geometry with
three 32 byte colour names, `PBMG` bitmap, `PEPS` EPS. Struct sizes differ
between versions, and the length fields don't cover everything that follows, so
the reader in PDraw has to be followed.
