#!/usr/bin/env python3
"""kit/arena_ui/tools/make_referee_sprite.py

COLOSSEUM — turns a photo of the human referee into `kit/arena_ui/referee_sprite.js`,
a string-encoded sprite sheet in EXACTLY the format core/sprites.js documents
(one character per pixel, "." transparent, every other char indexing PALETTE
through CHARS, the whole thing fenced in `// BEGIN-DATA:<NAME>` sentinels so
tools/preview_sprites.py's extractor can read it back).

Python 3.12 STDLIB ONLY — no PIL, no numpy (CONTRACTS.md section 0, and the
same rule preview_sprites.py already keeps). The PNG *reader* below is the
mirror image of that file's ~30-line PNG *writer*: struct + zlib, 8-bit
RGB/RGBA, non-interlaced, all five scanline filters.

WHY A SOURCE-CODE SPRITE AND NOT AN EMBEDDED PHOTO. The shipped spar.html
must be self-contained (build_ui.py's two gates) and the repo's whole sprite
story is "no binary asset — pixel data stays small, readable and diffable in
git" (core/sprites.js header). A base64 photo satisfies the gates but not the
ethos: it is an opaque blob nobody can review in a diff, and it looks wrong
next to a 1990s-arcade HUD drawn entirely from 16x16 hand-authored sheets.
So the photo is converted ONCE, here, offline, and what ships is text.

WHAT IT PRODUCES. A 36x40 bust: the head is sampled from the photo, box-
downsampled and median-cut quantised to a small palette; the neck, shoulders
and the black-and-white striped referee shirt are authored here in code
(a photo of a person in a lanyard does not read as "referee" at 36 pixels —
the stripes do). Two frames:

    idle    arms down, at rest
    call    near arm raised — what the sprite switches to when a verdict lands

Usage:
    python3 kit/arena_ui/tools/make_referee_sprite.py            # write the module
    python3 kit/arena_ui/tools/make_referee_sprite.py --preview  # + a PNG to eyeball
    python3 kit/arena_ui/tools/make_referee_sprite.py --ascii    # + a terminal dump

Re-running with the same input is deterministic: same photo, same crop, same
bytes out. Non-zero exit on a photo it cannot read or a sheet that fails the
same invariants preview_sprites.py enforces (rectangular rows, known chars).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARENA_UI = HERE.parent
REPO_ROOT = ARENA_UI.parent.parent

DEFAULT_PHOTO = REPO_ROOT / "trong_tai.png"
DEFAULT_OUT = ARENA_UI / "referee_sprite.js"
DEFAULT_PREVIEW = HERE / "preview_referee.png"

# Sprite geometry. 36x40 rather than sprites.js's uniform 16x16: a human face
# needs the extra rows to stay recognisable, and nothing in sprites.js's format
# or in decodeSprite() assumes a square (it reads w/h off the sheet itself).
SPRITE_W, SPRITE_H = 36, 40

# The head is an ellipse — a bust silhouette, so the photo's real background
# (a wooden wall) never makes it into the sprite and the head reads as a shape
# against the HUD backdrop instead of a floating rectangle. The photo is
# sampled into this ellipse's BOUNDING BOX, not into the whole 36x40 frame:
# sampling into the frame and then masking puts the chin somewhere down in the
# shirt and crops it off (which is exactly what the first render did).
HEAD_CX, HEAD_CY = 17.5, 13.0
HEAD_RX, HEAD_RY = 12.0, 13.5
HEAD_X0, HEAD_Y0 = 6, 0              # bounding box origin, in sprite pixels
HEAD_W, HEAD_H = 24, 27

NECK_TOP, NECK_BOT = 24, 30          # rows [NECK_TOP, NECK_BOT)
NECK_X0, NECK_X1 = 14, 21            # inclusive
TORSO_TOP = 28                       # shoulders start here and run to the bottom

# Crop taken from the source photo, in source pixels: the head's own bounding
# box in the 694x786 original (hair line to chin, ear to ear), widened
# vertically to HEAD_W:HEAD_H so the face is not squashed on the way down.
# Clamped to the image, so a different photo still produces something.
CROP = (45, 0, 690, 725)

# 8 of the palette slots below are authored, and core/sprites.js's CHARS is
# 19 long (see CHAR_POOL) — so the photo gets the remaining 11. The alphabet is
# the hard cap: adding a colour here means taking one off the face.
N_PHOTO_COLOURS = 11                 # median-cut target for the head

# Authored (non-photo) palette entries, appended after the quantised ones.
# NOTE none of these may be COLORS.bg ('#0a0e16'): sprites.js's header warns
# that a shape made entirely of near-background linework vanishes into the HUD
# backdrop, and the first render of this sprite proved it — a pure-black rim
# and pure-black shirt stripes left a head with no edge and a row of floating
# white bars where the shirt should be.
RIM = "#2b3644"                      # silhouette outline, readable on COLORS.bg
STRIPE_DARK = "#1a222e"              # shirt dark stripe — dark, but not the backdrop
CLOTH = "#f2f5f8"                    # shirt light stripe
CLOTH_SHADE = "#c3ccd6"              # shirt light stripe, in shadow
COLLAR = "#141b25"                   # collar opening
WHISTLE = "#d7a13c"                  # the one warm accent on the whole sprite
CORD = "#8b96a3"                     # lanyard, and the shampoo bottle's cap
# The bottle. Violet on purpose: it must not be mistaken for a side or a verdict,
# and theme.js has already spent teal (sideA), amber (sideB), red (damage/verified),
# magenta (falseRecoil), grey (unproven) and blue (denied) on things that MEAN
# something. Violet is the only readable hue left that carries no meaning.
BOTTLE = "#9b6bd6"

# Characters used to encode palette indices, in order — NOT a free choice.
# core/sprites.js builds its char -> index map ONCE, at module load, from its
# own `CHARS` constant, and decodeSprite() consults that map for every sheet
# it is handed no matter whose palette comes in alongside. A sheet written in
# any other alphabet decodes to a fully transparent rectangle, silently (that
# function's own "unknown char -> alpha 0, never throw" rule). So the referee
# sheet is written in sprites.js's alphabet, read straight out of that file
# below, and core/ stays untouched: 19 characters, hence 19 palette slots.
CHAR_POOL_SOURCE = ARENA_UI / "core" / "sprites.js"


# ---------------------------------------------------------------------------
# 1. PNG reader — 8-bit RGB/RGBA, non-interlaced
# ---------------------------------------------------------------------------

class PhotoError(Exception):
    """The photo could not be read as a sprite source."""


def read_png(path: Path) -> tuple[int, int, list[list[tuple[int, int, int]]]]:
    """Decode `path` to (width, height, rows-of-RGB-triples).

    Deliberately narrow: 8-bit greyscale/RGB/RGBA, no interlacing, no palette
    images. Anything else raises PhotoError rather than guessing — this tool
    runs once by a human who can re-export the photo.
    """
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PhotoError(f"cannot read {path}: {exc}") from exc

    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PhotoError(f"{path.name} is not a PNG (bad signature)")

    pos, idat, ihdr = 8, [], None
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if tag == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
        pos += 12 + length

    if ihdr is None or not idat:
        raise PhotoError(f"{path.name}: no IHDR/IDAT chunks found")

    width, height, depth, colour, _comp, _filt, interlace = ihdr
    if depth != 8 or interlace != 0:
        raise PhotoError(
            f"{path.name}: need 8-bit non-interlaced, got depth={depth} interlace={interlace}"
        )
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colour)
    if channels is None:
        raise PhotoError(f"{path.name}: unsupported colour type {colour} (palette PNGs not handled)")

    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    if len(raw) < height * (stride + 1):
        raise PhotoError(f"{path.name}: truncated image data")

    rows: list[list[tuple[int, int, int]]] = []
    prev = bytearray(stride)
    read = 0
    for _y in range(height):
        filter_type = raw[read]
        read += 1
        line = bytearray(raw[read:read + stride])
        read += stride
        _unfilter(line, prev, filter_type, channels, stride)
        row = []
        for x in range(width):
            o = x * channels
            if channels >= 3:
                row.append((line[o], line[o + 1], line[o + 2]))
            else:
                grey = line[o]
                row.append((grey, grey, grey))
        rows.append(row)
        prev = line
    return width, height, rows


def _unfilter(line: bytearray, prev: bytearray, filter_type: int, bpp: int, stride: int) -> None:
    """Reverse one PNG scanline filter in place (RFC 2083 section 6)."""
    if filter_type == 0:
        return
    if filter_type == 1:                                   # Sub
        for i in range(bpp, stride):
            line[i] = (line[i] + line[i - bpp]) & 0xFF
    elif filter_type == 2:                                 # Up
        for i in range(stride):
            line[i] = (line[i] + prev[i]) & 0xFF
    elif filter_type == 3:                                 # Average
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
    elif filter_type == 4:                                 # Paeth
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
            line[i] = (line[i] + pred) & 0xFF
    else:
        raise PhotoError(f"unknown scanline filter {filter_type}")


# ---------------------------------------------------------------------------
# 2. downsample + median-cut quantise
# ---------------------------------------------------------------------------

def box_sample(rows, src_w, src_h, crop, out_w, out_h):
    """Average every source pixel falling in each destination cell.

    Box averaging, not nearest-neighbour: at a ~18x downscale a single sampled
    pixel lands wherever it lands (a specular highlight on a lens, one dark
    hair), and the result is speckled noise rather than a face. Averaging is
    what makes 36 pixels of cheek read as a cheek.
    """
    x0, y0, x1, y1 = crop
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(src_w, x1), min(src_h, y1)
    if x1 - x0 < out_w or y1 - y0 < out_h:
        raise PhotoError(f"crop {crop} is too small for a {out_w}x{out_h} sprite")

    cw, ch = x1 - x0, y1 - y0
    out = []
    for oy in range(out_h):
        sy0 = y0 + (oy * ch) // out_h
        sy1 = max(sy0 + 1, y0 + ((oy + 1) * ch) // out_h)
        row = []
        for ox in range(out_w):
            sx0 = x0 + (ox * cw) // out_w
            sx1 = max(sx0 + 1, x0 + ((ox + 1) * cw) // out_w)
            r = g = b = n = 0
            for sy in range(sy0, sy1):
                src = rows[sy]
                for sx in range(sx0, sx1):
                    pr, pg, pb = src[sx]
                    r += pr
                    g += pg
                    b += pb
                    n += 1
            row.append((r // n, g // n, b // n))
        out.append(row)
    return out


def median_cut(pixels: list[tuple[int, int, int]], n_colours: int) -> list[tuple[int, int, int]]:
    """Classic median cut: repeatedly split the box with the widest channel
    spread at that channel's median, then average each final box.

    Chosen over k-means because it is deterministic with no seeding, which is
    what makes re-running this tool produce byte-identical output.
    """
    if not pixels:
        return []
    boxes = [list(pixels)]
    while len(boxes) < n_colours:
        target, spread = None, -1
        for box in boxes:
            if len(box) < 2:
                continue
            for ch in range(3):
                vals = [p[ch] for p in box]
                s = max(vals) - min(vals)
                if s > spread:
                    target, spread, split_ch = box, s, ch
        if target is None or spread <= 0:
            break
        target.sort(key=lambda p: p[split_ch])
        mid = len(target) // 2
        boxes.remove(target)
        boxes.extend([target[:mid], target[mid:]])

    out = []
    for box in boxes:
        if not box:
            continue
        n = len(box)
        out.append((
            sum(p[0] for p in box) // n,
            sum(p[1] for p in box) // n,
            sum(p[2] for p in box) // n,
        ))
    # Sorted by luminance so the palette reads dark -> light in the source
    # file, and so a small edit to the crop does not reshuffle every char.
    out.sort(key=lambda c: c[0] * 299 + c[1] * 587 + c[2] * 114)
    return out


def nearest(colour, palette) -> int:
    best_i, best_d = 0, None
    for i, p in enumerate(palette):
        d = (colour[0] - p[0]) ** 2 + (colour[1] - p[1]) ** 2 + (colour[2] - p[2]) ** 2
        if best_d is None or d < best_d:
            best_i, best_d = i, d
    return best_i


def to_hex(colour) -> str:
    return "#%02x%02x%02x" % colour


# ---------------------------------------------------------------------------
# 3. compose the bust
# ---------------------------------------------------------------------------

def in_head(x: int, y: int) -> bool:
    dx = (x + 0.5 - HEAD_CX) / HEAD_RX
    dy = (y + 0.5 - HEAD_CY) / HEAD_RY
    return dx * dx + dy * dy <= 1.0


def torso_span(y: int) -> tuple[int, int] | None:
    """Inclusive x-range of the shoulders at row `y` — a short ramp out from
    the neck to full width, so the bust has sloped shoulders, not a brick."""
    if y < TORSO_TOP:
        return None
    half = min(17, 7 + (y - TORSO_TOP) * 4)
    return (SPRITE_W // 2 - half, SPRITE_W // 2 + half)


def read_core_chars() -> str:
    """The `CHARS` string core/sprites.js decodes every sheet through.

    Extracted with that file's own documented `// BEGIN-DATA:<NAME>` sentinel
    convention rather than hardcoded here, so if someone ever adds a palette
    entry over there this tool picks it up instead of quietly emitting a sheet
    that decodes to nothing.
    """
    try:
        text = CHAR_POOL_SOURCE.read_text(encoding="utf-8")
    except OSError as exc:
        raise PhotoError(f"cannot read {CHAR_POOL_SOURCE}: {exc}") from exc
    marker = "// BEGIN-DATA:CHARS"
    start = text.find(marker)
    end = text.find("// END-DATA:CHARS", start + 1)
    if start < 0 or end < 0:
        raise PhotoError(f"{CHAR_POOL_SOURCE.name}: no BEGIN/END-DATA:CHARS block")
    body = text[start + len(marker):end].strip()
    prefix = "export const CHARS = "
    if not body.startswith(prefix) or not body.endswith(";"):
        raise PhotoError(f"{CHAR_POOL_SOURCE.name}: CHARS block is not the expected shape")
    chars = json.loads(body[len(prefix):-1])
    if not isinstance(chars, str) or len(set(chars)) != len(chars) or "." in chars:
        raise PhotoError(f"{CHAR_POOL_SOURCE.name}: CHARS must be a string of distinct non-'.' chars")
    return chars


def build_frames(photo_rows, src_w, src_h):
    """Return ({frame_name: char-grid}, palette_hex, chars)."""
    char_pool = read_core_chars()
    head = box_sample(photo_rows, src_w, src_h, CROP, HEAD_W, HEAD_H)

    # Quantise ONLY the pixels that survive the head mask — letting the wooden
    # wall vote would spend half the palette on colours no pixel ever uses.
    head_pixels = [
        head[hy][hx]
        for hy in range(HEAD_H) for hx in range(HEAD_W)
        if in_head(HEAD_X0 + hx, HEAD_Y0 + hy)
    ]
    photo_palette = median_cut(head_pixels, N_PHOTO_COLOURS)

    palette = [to_hex(c) for c in photo_palette] + [
        RIM, STRIPE_DARK, CLOTH, CLOTH_SHADE, COLLAR, WHISTLE, CORD, BOTTLE,
    ]
    if len(palette) > len(char_pool):
        raise PhotoError(
            f"palette needs {len(palette)} slots but core/sprites.js's CHARS has "
            f"{len(char_pool)} — lower N_PHOTO_COLOURS"
        )
    chars = char_pool[:len(palette)]

    base = len(photo_palette)
    ink = {
        "rim": chars[base],
        "dark": chars[base + 1],
        "cloth": chars[base + 2],
        "shade": chars[base + 3],
        "collar": chars[base + 4],
        "whistle": chars[base + 5],
        "cord": chars[base + 6],
        "bottle": chars[base + 7],
        # Mid-tone skin, reused for the neck and the raised hand so those
        # authored parts stay in the same colour family as the sampled face.
        "skin": chars[_skin_index(head, photo_palette)],
        "skin_dark": chars[max(0, _skin_index(head, photo_palette) - 3)],
    }

    grid = [["." for _ in range(SPRITE_W)] for _ in range(SPRITE_H)]

    # -- head, straight from the photo, masked to the ellipse --
    for hy in range(HEAD_H):
        for hx in range(HEAD_W):
            x, y = HEAD_X0 + hx, HEAD_Y0 + hy
            if 0 <= x < SPRITE_W and 0 <= y < SPRITE_H and in_head(x, y):
                grid[y][x] = chars[nearest(head[hy][hx], photo_palette)]

    # -- neck, under the jaw, before the shirt goes on over it --
    for y in range(NECK_TOP, NECK_BOT):
        for x in range(NECK_X0, NECK_X1 + 1):
            if grid[y][x] == ".":
                grid[y][x] = ink["skin"]
        grid[y][NECK_X0] = ink["skin_dark"]
        grid[y][NECK_X1] = ink["skin_dark"]

    idle = [row[:] for row in grid]
    call = [row[:] for row in grid]
    _draw_shirt(idle, ink, raised=False)
    _draw_shirt(call, ink, raised=True)
    for frame in (idle, call):
        _outline(frame, ink["rim"])

    return {"idle": idle, "call": call}, palette, chars


def _skin_index(head, photo_palette) -> int:
    """Index of the palette entry nearest the average cheek colour."""
    cheek = [head[y][x] for y in range(13, 19) for x in range(4, 9)]
    n = len(cheek)
    avg = (
        sum(c[0] for c in cheek) // n,
        sum(c[1] for c in cheek) // n,
        sum(c[2] for c in cheek) // n,
    )
    return nearest(avg, photo_palette)


def _draw_shirt(grid, ink, raised: bool):
    """The black-and-white striped referee shirt, authored (not photographed).

    Vertical stripes two pixels wide: the single most legible "this one is the
    referee" signal at this size, and it survives the 3x nearest-neighbour
    blow-up the HUD draws sprites at without moireing.
    """
    for y in range(TORSO_TOP, SPRITE_H):
        span = torso_span(y)
        if span is None:
            continue
        left, right = span
        for x in range(max(0, left), min(SPRITE_W, right + 1)):
            dark = ((x // 2) % 2) == 0
            edge = x < left + 2 or x > right - 2
            grid[y][x] = ink["dark"] if dark else (ink["shade"] if edge else ink["cloth"])

    # Collar: a V opening under the neck, widening as it goes down.
    for i in range(3):
        y = TORSO_TOP + i
        if y >= SPRITE_H:
            break
        for x in range(16 - i, 20 + i):
            if 0 <= x < SPRITE_W:
                grid[y][x] = ink["collar"]

    # Lanyard + whistle: the second "referee" cue after the stripes, and the
    # only warm colour on the sprite, so the eye lands on the chest.
    for i, y in enumerate(range(TORSO_TOP + 1, TORSO_TOP + 5)):
        if y >= SPRITE_H:
            break
        for x in (15 - i, 21 + i):
            if 0 <= x < SPRITE_W:
                grid[y][x] = ink["cord"]
    for y in range(TORSO_TOP + 4, min(SPRITE_H, TORSO_TOP + 7)):
        for x in range(17, 20):
            grid[y][x] = ink["whistle"]

    if not raised:
        # Arm down, bottle held at the hip on the near side — in front of the
        # shirt, so it reads as carried rather than floating beside him.
        _draw_bottle(grid, ink, 27, 28)
        for y in range(32, 35):                              # fingers round it
            grid[y][26] = ink["skin"]
        grid[31][26] = ink["skin_dark"]
        return

    # The raised near arm: a forearm up the right of the frame, hand at the
    # top, bottle held in it — the pose a verdict switches to. Three widths,
    # so the shape still reads as sleeve -> wrist -> hand at 3 pixels across:
    # the sleeve keeps the shirt's stripes, the forearm narrows, the hand
    # flares back out.
    for y in range(TORSO_TOP + 2, SPRITE_H):                 # sleeve
        for x in range(30, 35):
            dark = ((x // 2) % 2) == 0
            grid[y][x] = ink["dark"] if dark else ink["cloth"]
    for y in range(21, TORSO_TOP + 2):                       # bare forearm
        for x in range(31, 34):
            grid[y][x] = ink["skin"]
        grid[y][31] = ink["skin_dark"]                       # inner-edge shadow

    # Bottle first, THEN the hand: the fingers have to close over its lower
    # half or it looks balanced on top of a fist rather than gripped.
    _draw_bottle(grid, ink, 29, 7)
    for y in range(17, 21):                                  # hand
        for x in range(30, 34):
            grid[y][x] = ink["skin"]
    grid[17][29] = ink["skin_dark"]                          # thumb, over the bottle
    grid[18][29] = ink["skin_dark"]
    for y in range(18, 20):                                  # finger split
        grid[y][32] = ink["skin_dark"]


# The shampoo bottle, 6x11, drawn from a tiny string sheet of its own so the
# shape is editable as a picture rather than as a pile of range() calls.
# Legend: o outline · c cap · b body · l label · '.' leave what is underneath.
#
# The `o` ring is not decoration. The bottle is held IN FRONT OF the striped
# shirt, and `_outline()` below only rims the silhouette against transparency —
# it cannot see an internal boundary. Without its own outline the bottle's edge
# dissolves into whichever stripe it happens to overlap (the first render of the
# idle pose did exactly that), the same class of mistake as drawing linework in
# COLORS.bg.
# A full `o` ring turned the bottle into a dark box with a stripe of colour in
# it — at 6 pixels across, a 1px border on all four sides eats most of the
# shape. The ring is therefore only where it earns its keep: the two vertical
# edges that actually abut a shirt stripe, plus a base. The cap is its own
# colour and needs no help separating.
_BOTTLE = (
    "..cc..",
    "..cc..",
    ".oooo.",
    "obbbbo",
    "obbbbo",
    "ollllo",
    "obbbbo",
    "obbbbo",
    "obbbbo",
    "obbbbo",
    ".oooo.",
)
_BOTTLE_INK = {"o": "rim", "c": "cord", "b": "bottle", "l": "cloth"}


def _draw_bottle(grid, ink, x0: int, y0: int) -> None:
    """Blit `_BOTTLE` with its top-left at (x0, y0), clipped to the sprite."""
    for dy, row in enumerate(_BOTTLE):
        y = y0 + dy
        if not 0 <= y < SPRITE_H:
            continue
        for dx, ch in enumerate(row):
            x = x0 + dx
            if ch == "." or not 0 <= x < SPRITE_W:
                continue
            grid[y][x] = ink[_BOTTLE_INK[ch]]


def _outline(grid, rim_char: str) -> None:
    """One-pixel rim around the whole silhouette, drawn LAST so it wraps head,
    shirt and raised arm as a single shape rather than three."""
    filled = [[cell != "." for cell in row] for row in grid]
    for y in range(SPRITE_H):
        for x in range(SPRITE_W):
            if filled[y][x]:
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < SPRITE_W and 0 <= ny < SPRITE_H and filled[ny][nx]:
                        grid[y][x] = rim_char
                        break
                else:
                    continue
                break


# ---------------------------------------------------------------------------
# 4. emit the module
# ---------------------------------------------------------------------------

MODULE_TEMPLATE = '''// kit/arena_ui/referee_sprite.js
//
// COLOSSEUM — THE REFEREE. Generated, do not hand-edit:
//
//     python3 kit/arena_ui/tools/make_referee_sprite.py
//
// from `{photo}`. Same string-sheet format core/sprites.js documents in full
// (one char per pixel, "." transparent, every other char indexing PALETTE via
// its position in CHARS) and the same `// BEGIN-DATA:<NAME>` sentinels, so
// tools/preview_sprites.py's extractor reads this file with no changes.
//
// This lives BESIDE core/ rather than inside it on purpose: core/ is
// byte-identical between this kit and Day26-Colosseum-Agent-Arena
// (CONTRACTS.md section 10), and a per-cohort photo is exactly the kind of
// thing that must not fork that shared surface. spar.src.html imports it
// directly; build_ui.py inlines it like any other local module.
//
// {w}x{h}, two frames:
//   idle   at rest, between verdicts
//   call   near arm raised — the pose a verdict switches to
//
// The head is sampled from the photo and quantised to {n_photo} colours; the
// neck, shoulders and striped shirt are authored in the generator (a photo of
// a person in a lanyard does not read as "referee" at {w} pixels; the stripes
// do). Decode it exactly like core/sprites.js's own sheets:
//
//     import {{ decodeAll, drawSprite }} from './core/sprites.js';
//     import {{ REFEREE_PALETTE, REFEREE_SHEETS }} from './referee_sprite.js';
//     const referee = decodeAll(REFEREE_SHEETS, REFEREE_PALETTE);
//
// decodeSprite() reads width/height off the sheet itself, so a non-16x16 sheet
// needs nothing special from it. What it does NOT take from the caller is the
// alphabet: it maps characters through sprites.js's own CHARS, always, and
// silently renders an unknown character transparent. So REFEREE_CHARS below is
// sprites.js's CHARS (a prefix of it), by construction — only the PALETTE the
// characters point AT is this file's own. Adding a colour here means dropping
// one; there are exactly {n_chars} slots.

// BEGIN-DATA:REFEREE_PALETTE
export const REFEREE_PALETTE = {palette};
// END-DATA:REFEREE_PALETTE

// BEGIN-DATA:REFEREE_CHARS
export const REFEREE_CHARS = {chars};
// END-DATA:REFEREE_CHARS

// BEGIN-DATA:REFEREE_SHEETS
export const REFEREE_SHEETS = {sheets};
// END-DATA:REFEREE_SHEETS
'''


def render_module(frames, palette, chars, photo_name: str) -> str:
    palette_json = "[\n" + ",\n".join(f'  "{c}"' for c in palette) + "\n]"
    sheets_json = "{\n" + ",\n".join(
        f'  "{name}": [\n' + ",\n".join(f'    "{"".join(row)}"' for row in grid) + "\n  ]"
        for name, grid in frames.items()
    ) + "\n}"
    return MODULE_TEMPLATE.format(
        photo=photo_name,
        w=SPRITE_W,
        h=SPRITE_H,
        n_photo=N_PHOTO_COLOURS,
        n_chars=len(chars),
        palette=palette_json,
        chars=json.dumps("".join(chars)),
        sheets=sheets_json,
    )


def check_sheets(frames, chars) -> list[str]:
    """The same invariants preview_sprites.py enforces on core/sprites.js."""
    problems = []
    known = set(chars) | {"."}
    for name, grid in frames.items():
        if len(grid) != SPRITE_H:
            problems.append(f"{name}: {len(grid)} rows, expected {SPRITE_H}")
        for i, row in enumerate(grid):
            if len(row) != SPRITE_W:
                problems.append(f"{name} row {i}: {len(row)} px, expected {SPRITE_W}")
            bad = sorted({c for c in row if c not in known})
            if bad:
                problems.append(f"{name} row {i}: unknown chars {bad}")
    return problems


# ---------------------------------------------------------------------------
# 5. previews
# ---------------------------------------------------------------------------

def write_png(path: Path, width: int, height: int, framebuffer: bytearray) -> None:
    """Flat RGB framebuffer -> PNG. Same encoder as tools/preview_sprites.py."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(framebuffer[y * stride:(y + 1) * stride])
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))


def write_preview(path: Path, frames, palette, chars, scale: int = 8) -> None:
    """Every frame side by side on the HUD background colour."""
    bg = (10, 14, 22)                                     # theme.js COLORS.bg
    gap = 8
    cols = len(frames)
    w = (SPRITE_W * cols + gap * (cols + 1)) * scale
    h = (SPRITE_H + gap * 2) * scale
    fb = bytearray()
    for _ in range(w * h):
        fb.extend(bg)

    index = {c: i for i, c in enumerate(chars)}

    def put(px, py, rgb):
        if 0 <= px < w and 0 <= py < h:
            o = (py * w + px) * 3
            fb[o], fb[o + 1], fb[o + 2] = rgb

    for fi, grid in enumerate(frames.values()):
        ox = (gap + fi * (SPRITE_W + gap)) * scale
        oy = gap * scale
        for y, row in enumerate(grid):
            for x, ch in enumerate(row):
                if ch == ".":
                    continue
                hexcol = palette[index[ch]]
                rgb = (int(hexcol[1:3], 16), int(hexcol[3:5], 16), int(hexcol[5:7], 16))
                for sy in range(scale):
                    for sx in range(scale):
                        put(ox + x * scale + sx, oy + y * scale + sy, rgb)
    write_png(path, w, h, fb)


def print_ascii(frames, palette, chars) -> None:
    index = {c: i for i, c in enumerate(chars)}
    for name, grid in frames.items():
        print(f"\n--- {name} ---")
        for row in grid:
            line = ""
            for ch in row:
                if ch == ".":
                    line += "  "
                    continue
                hexcol = palette[index[ch]]
                r, g, b = int(hexcol[1:3], 16), int(hexcol[3:5], 16), int(hexcol[5:7], 16)
                line += f"\x1b[48;2;{r};{g};{b}m  \x1b[0m"
            print(line)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo", type=Path, default=DEFAULT_PHOTO, help="source PNG (default: trong_tai.png)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="module to write")
    ap.add_argument("--preview", action="store_true", help=f"also write {DEFAULT_PREVIEW.name}")
    ap.add_argument("--ascii", action="store_true", help="also dump the frames to the terminal")
    ap.add_argument("--dry-run", action="store_true", help="build and check, but write nothing")
    args = ap.parse_args(argv)

    try:
        src_w, src_h, rows = read_png(args.photo)
        frames, palette, chars = build_frames(rows, src_w, src_h)
    except PhotoError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1

    problems = check_sheets(frames, chars)
    if problems:
        for p in problems:
            print(f"FATAL: {p}", file=sys.stderr)
        return 1

    if args.ascii:
        print_ascii(frames, palette, chars)
    if args.preview:
        write_preview(DEFAULT_PREVIEW, frames, palette, chars)
        print(f"wrote {DEFAULT_PREVIEW}")

    if args.dry_run:
        print(f"ok (dry run): {len(frames)} frames, {len(palette)} colours, {SPRITE_W}x{SPRITE_H}")
        return 0

    module = render_module(frames, palette, chars, args.photo.name)
    args.out.write_text(module, encoding="utf-8")
    print(f"wrote {args.out} ({len(module):,} bytes) — "
          f"{len(frames)} frames, {len(palette)} colours, {SPRITE_W}x{SPRITE_H}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
