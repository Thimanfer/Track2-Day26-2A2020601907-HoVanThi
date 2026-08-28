"""tests/test_referee_sprite.py — the referee sprite must actually decode.

COLOSSEUM — `kit/arena_ui/referee_sprite.js` is generated from a photo by
`kit/arena_ui/tools/make_referee_sprite.py` and drawn by spar.src.html's
`drawReferee`. Every failure mode this file guards is SILENT: the HUD keeps
rendering, the build gate still says "self-contained: PASS", and the referee
is simply not there. There is no exception to catch and no console error to
notice — which is exactly why it needs a test rather than a look.

The two that actually happened while writing the sprite:

  1. THE WRONG ALPHABET. core/sprites.js builds its character -> palette-index
     map ONCE, at module load, from its own `CHARS` constant, and
     decodeSprite() consults that map for every sheet it is handed no matter
     whose palette came in with it. Its documented "unknown character ->
     alpha 0, never throw" rule then turns a sheet written in any other
     alphabet into a fully transparent rectangle. The first generated sheet
     used a-z and decoded to nothing at all.

  2. THE VANISHING SILHOUETTE. sprites.js's own header warns that linework
     drawn in a colour that sits on top of COLORS.bg blends into the HUD
     backdrop. The first render's rim and shirt stripes were near-black, and
     the referee came out as a floating head over a row of white bars.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
ARENA_UI = REPO_ROOT / "kit" / "arena_ui"
SPRITE_JS = ARENA_UI / "referee_sprite.js"
CORE_SPRITES_JS = ARENA_UI / "core" / "sprites.js"
SPAR_SRC = ARENA_UI / "spar.src.html"
GENERATOR = ARENA_UI / "tools" / "make_referee_sprite.py"
PHOTO = REPO_ROOT / "trong_tai.png"

# theme.js COLORS.bg — the one colour a silhouette may not be drawn in.
HUD_BG = "#0a0e16"

# make_referee_sprite.BOTTLE — the shampoo bottle's body, and the only violet on
# the sprite. Chosen so it cannot be read as a side or a verdict: theme.js has
# already spent teal, amber, red, magenta, grey and blue on things that mean
# something.
BOTTLE_VIOLET = "#9b6bd6"

HEX_RE = re.compile(r"^#[0-9a-f]{6}$")


def extract_block(js_text: str, name: str):
    """The `// BEGIN-DATA:<name>` ... `// END-DATA:<name>` convention every
    sprite-data file in kit/arena_ui documents in its own header."""
    m = re.search(
        r"// BEGIN-DATA:" + re.escape(name) + r"\s*\n(.*?)// END-DATA:" + re.escape(name),
        js_text,
        re.S,
    )
    assert m, f"no BEGIN/END-DATA:{name} block"
    body = m.group(1).strip()
    prefix = f"export const {name} = "
    assert body.startswith(prefix), f"{name} block does not start with {prefix!r}"
    assert body.endswith(";"), f"{name} block does not end with ';'"
    return json.loads(body[len(prefix):-1])


@pytest.fixture(scope="module")
def sprite():
    assert SPRITE_JS.is_file(), f"{SPRITE_JS} missing — run tools/make_referee_sprite.py"
    text = SPRITE_JS.read_text(encoding="utf-8")
    return {
        "palette": extract_block(text, "REFEREE_PALETTE"),
        "chars": extract_block(text, "REFEREE_CHARS"),
        "sheets": extract_block(text, "REFEREE_SHEETS"),
    }


@pytest.fixture(scope="module")
def core_chars():
    return extract_block(CORE_SPRITES_JS.read_text(encoding="utf-8"), "CHARS")


def test_sheet_is_written_in_core_sprites_own_alphabet(sprite, core_chars):
    """decodeSprite() maps characters through core/sprites.js's CHARS, always.

    A sheet in any other alphabet decodes to a fully transparent rectangle
    without raising — the referee just silently is not on the stage.
    """
    assert core_chars.startswith(sprite["chars"]), (
        "REFEREE_CHARS must be a prefix of core/sprites.js's CHARS "
        f"({sprite['chars']!r} vs {core_chars!r}) — regenerate with "
        "tools/make_referee_sprite.py"
    )


def test_every_character_used_resolves_to_a_colour(sprite):
    known = set(sprite["chars"]) | {"."}
    for name, rows in sprite["sheets"].items():
        used = {c for row in rows for c in row}
        unknown = sorted(used - known)
        assert not unknown, f"frame {name!r} uses characters with no palette entry: {unknown}"


def test_palette_and_chars_line_up(sprite):
    assert len(sprite["palette"]) == len(sprite["chars"]), (
        "CHARS[i] <-> PALETTE[i]: a palette longer than the alphabet has "
        "entries nothing can reference; shorter, and a character decodes to "
        "undefined -> transparent"
    )
    assert len(set(sprite["chars"])) == len(sprite["chars"]), "duplicate character in REFEREE_CHARS"
    for colour in sprite["palette"]:
        assert HEX_RE.match(colour), f"palette entry {colour!r} is not #rrggbb lowercase"


def test_no_palette_entry_disappears_into_the_hud_background(sprite):
    """sprites.js's header: a shape drawn in COLORS.bg blends into the
    backdrop. Fine for a deliberate soft edge on a 16x16 icon, fatal for the
    rim and stripes that are the referee's whole silhouette."""
    assert HUD_BG not in sprite["palette"], (
        f"a palette entry is exactly COLORS.bg ({HUD_BG}) — that part of the "
        "sprite will be invisible against the HUD"
    )


def test_frames_are_rectangular_and_the_same_size(sprite):
    sheets = sprite["sheets"]
    assert "idle" in sheets, "drawReferee falls back to REFEREE.idle; it must exist"
    assert "call" in sheets, "the raised-arm frame a ruling switches to"

    sizes = set()
    for name, rows in sheets.items():
        assert rows, f"frame {name!r} is empty"
        widths = {len(row) for row in rows}
        assert len(widths) == 1, f"frame {name!r} has ragged rows: {sorted(widths)}"
        sizes.add((widths.pop(), len(rows)))
    assert len(sizes) == 1, f"frames differ in size ({sizes}) — the panel layout assumes one"


def test_frames_are_not_blank(sprite):
    """A sheet of nothing but '.' passes every structural check above and
    renders an empty panel."""
    for name, rows in sprite["sheets"].items():
        painted = sum(1 for row in rows for c in row if c != ".")
        total = sum(len(row) for row in rows)
        assert painted > total * 0.3, f"frame {name!r} is {painted}/{total} painted — near-blank"


def test_the_referee_is_holding_the_bottle_in_both_frames(sprite):
    """The bottle is drawn LAST, over the shirt, from its own little string
    sheet — so a geometry change that moves the arm or the torso can push it
    off-frame or bury it under a later blit without anything failing. It is
    also the only violet on the sprite, which makes it exactly checkable."""
    bottle_index = sprite["palette"].index(BOTTLE_VIOLET)
    bottle_char = sprite["chars"][bottle_index]
    for name, rows in sprite["sheets"].items():
        n = sum(row.count(bottle_char) for row in rows)
        assert n >= 8, f"frame {name!r} has {n} bottle pixels — it is gone or clipped"


def test_the_two_frames_actually_differ(sprite):
    assert sprite["sheets"]["idle"] != sprite["sheets"]["call"], (
        "idle and call are identical — a ruling would change nothing on screen"
    )


def test_spar_view_imports_and_draws_it(sprite):
    """The sprite existing is not the same as the HUD drawing it."""
    src = SPAR_SRC.read_text(encoding="utf-8")
    assert "from './referee_sprite.js'" in src, "spar.src.html does not import the referee sheet"
    assert "decodeAll(REFEREE_SHEETS, REFEREE_PALETTE)" in src, "the sheet is imported but never decoded"
    assert "drawReferee(LAYOUT.referee" in src, "drawReferee is defined but never called from render()"


@pytest.mark.skipif(not PHOTO.is_file(), reason="source photo not present in this checkout")
def test_regenerating_from_the_photo_reproduces_the_committed_file():
    """The generator is documented as deterministic (median cut, no seeding,
    no randomness) so the shipped sheet can be re-derived and reviewed. If
    this fails, either the generator drifted or the .js was hand-edited —
    both of which its own header forbids."""
    spec = importlib.util.spec_from_file_location("make_referee_sprite", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    src_w, src_h, rows = mod.read_png(PHOTO)
    frames, palette, chars = mod.build_frames(rows, src_w, src_h)
    regenerated = mod.render_module(frames, palette, chars, PHOTO.name)

    assert regenerated == SPRITE_JS.read_text(encoding="utf-8"), (
        "referee_sprite.js does not match what the generator produces from "
        f"{PHOTO.name} — re-run tools/make_referee_sprite.py"
    )
