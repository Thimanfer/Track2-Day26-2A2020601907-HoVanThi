// kit/arena_ui/referee_sprite.js
//
// COLOSSEUM — THE REFEREE. Generated, do not hand-edit:
//
//     python3 kit/arena_ui/tools/make_referee_sprite.py
//
// from `trong_tai.png`. Same string-sheet format core/sprites.js documents in full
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
// 36x40, two frames:
//   idle   at rest, between verdicts
//   call   near arm raised — the pose a verdict switches to
//
// The head is sampled from the photo and quantised to 11 colours; the
// neck, shoulders and striped shirt are authored in the generator (a photo of
// a person in a lanyard does not read as "referee" at 36 pixels; the stripes
// do). Decode it exactly like core/sprites.js's own sheets:
//
//     import { decodeAll, drawSprite } from './core/sprites.js';
//     import { REFEREE_PALETTE, REFEREE_SHEETS } from './referee_sprite.js';
//     const referee = decodeAll(REFEREE_SHEETS, REFEREE_PALETTE);
//
// decodeSprite() reads width/height off the sheet itself, so a non-16x16 sheet
// needs nothing special from it. What it does NOT take from the caller is the
// alphabet: it maps characters through sprites.js's own CHARS, always, and
// silently renders an unknown character transparent. So REFEREE_CHARS below is
// sprites.js's CHARS (a prefix of it), by construction — only the PALETTE the
// characters point AT is this file's own. Adding a colour here means dropping
// one; there are exactly 19 slots.

// BEGIN-DATA:REFEREE_PALETTE
export const REFEREE_PALETTE = [
  "#3a3530",
  "#5d4c3f",
  "#876049",
  "#a37459",
  "#917f74",
  "#a68371",
  "#b5866a",
  "#c38f6f",
  "#b59685",
  "#c89b81",
  "#cdc4ba",
  "#2b3644",
  "#1a222e",
  "#f2f5f8",
  "#c3ccd6",
  "#141b25",
  "#d7a13c",
  "#8b96a3",
  "#9b6bd6"
];
// END-DATA:REFEREE_PALETTE

// BEGIN-DATA:REFEREE_CHARS
export const REFEREE_CHARS = "KkoSsLWGgRrCcAaBbFf";
// END-DATA:REFEREE_CHARS

// BEGIN-DATA:REFEREE_SHEETS
export const REFEREE_SHEETS = {
  "idle": [
    "..........CCCggokkkooSCCC...........",
    ".........CCrskKKKKKKKkooCC..........",
    "........CCroKKKKKKKKKKKkoCC.........",
    ".......CCrkKKKKKKKKKKKKKkoCC........",
    ".......CrkKKKKKkkkkkkkKKKkoC........",
    "......CCoKKKKkoSSSSWWSSoKKkCC.......",
    "......CsKKKKkSWGGGGGGGWWWKKoC.......",
    ".....CCKKKKkoWWGGRRGGGGGRRKoCC......",
    ".....CgKKKKkLWWWLWGGGGGGRRsooC......",
    ".....CgKKKkSLoooooooWGGGRRRkoC......",
    ".....CrkKKkgsKoLLoooSWSSoogkoC......",
    ".....CrkKKkkokooooookoooooSooC......",
    ".....CrsKKoLSkoookoookKkoSSokC......",
    ".....CrookLgGSSSooSSkoKkkkoSkC......",
    ".....CRoSkLgRRSSWSSSkGokoookkC......",
    ".....CrSooLgGRRWSookSRGkSSSgoC......",
    ".....CrLoSLLWGGGWSoWWWGSooSgoC......",
    ".....CrrLLLLSWWWSSSooooooSSRSC......",
    ".....CCrgLLSSSSSSSSSSoooSSWWCC......",
    "......CrrsLSSSSSoSSooooSSSSSC.......",
    "......CCgsSSSSSSSkoWGGSkoSSCC.......",
    ".......CgsSSSSSSSSSSSWSkoSSC........",
    ".......CCsSooSSSSSSSSSSoSSCC........",
    "........CCSooooSSWWSSooSSCC.........",
    ".........CCookSoSWWWWSSSCC..........",
    "..........CCCoSoooSWWSCCC...........",
    "............CCSWWkWWWSC.............",
    "..........CCCCSWWWWWWSCCCCC.CCCC....",
    "......CCCCCaccAABBBBccAAccCCCFFC....",
    "..CCCCCaccAAccAFBBBBBFAAccAAcFFCCCC.",
    "CCCaccAAccAAccFBBBBBBBFAccAACCCCccCC",
    "CcaAccAAccAAcFAAccAAccAFccSCffffCcaa",
    "CcaAccAAccAAFcAAcbbbccAAFcWCffffCcaa",
    "CcaAccAAccAAccAAcbbbccAAccWCAAAACcaa",
    "CcaAccAAccAAccAAcbbbccAAccWCffffCcaa",
    "CcaAccAAccAAccAAccAAccAAccACffffCcaa",
    "CcaAccAAccAAccAAccAAccAAccACffffCcaa",
    "CcaAccAAccAAccAAccAAccAAccACffffCcaa",
    "CcaAccAAccAAccAAccAAccAAccAACCCCccaa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccaa"
  ],
  "call": [
    "..........CCCggokkkooSCCC...........",
    ".........CCrskKKKKKKKkooCC..........",
    "........CCroKKKKKKKKKKKkoCC.........",
    ".......CCrkKKKKKKKKKKKKKkoCC........",
    ".......CrkKKKKKkkkkkkkKKKkoC........",
    "......CCoKKKKkoSSSSWWSSoKKkCC.......",
    "......CsKKKKkSWGGGGGGGWWWKKoC.CCCC..",
    ".....CCKKKKkoWWGGRRGGGGGRRKoCCCFFC..",
    ".....CgKKKKkLWWWLWGGGGGGRRsooCCFFCC.",
    ".....CgKKKkSLoooooooWGGGRRRkoCCCCCCC",
    ".....CrkKKkgsKoLLoooSWSSoogkoCffffCC",
    ".....CrkKKkkokooooookoooooSooCffffCC",
    ".....CrsKKoLSkoookoookKkoSSokCAAAACC",
    ".....CrookLgGSSSooSSkoKkkkoSkCffffCC",
    ".....CRoSkLgRRSSWSSSkGokoookkCffffCC",
    ".....CrSooLgGRRWSookSRGkSSSgoCffffCC",
    ".....CrLoSLLWGGGWSoWWWGSooSgoCffffCC",
    ".....CrrLLLLSWWWSSSooooooSSRSSWWWWCC",
    ".....CCrgLLSSSSSSSSSSoooSSWWCSWWSWC.",
    "......CrrsLSSSSSoSSooooSSSSSCCWWSWC.",
    "......CCgsSSSSSSSkoWGGSkoSSCCCWWWWC.",
    ".......CgsSSSSSSSSSSSWSkoSSC.CCSWWC.",
    ".......CCsSooSSSSSSSSSSoSSCC..CSWWC.",
    "........CCSooooSSWWSSooSSCC...CSWWC.",
    ".........CCookSoSWWWWSSSCC....CSWWC.",
    "..........CCCoSoooSWWSCCC.....CSWWC.",
    "............CCSWWkWWWSC.......CSWWC.",
    "..........CCCCSWWWWWWSCCCCC...CSWWC.",
    "......CCCCCaccAABBBBccAAccCCCCCSWWC.",
    "..CCCCCaccAAccAFBBBBBFAAccAAccCSWWCC",
    "CCCaccAAccAAccFBBBBBBBFAccAAccAAccAC",
    "CcaAccAAccAAcFAAccAAccAFccAAccAAccAa",
    "CcaAccAAccAAFcAAcbbbccAAFcAAccAAccAa",
    "CcaAccAAccAAccAAcbbbccAAccAAccAAccAa",
    "CcaAccAAccAAccAAcbbbccAAccAAccAAccAa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccAa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccAa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccAa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccAa",
    "CcaAccAAccAAccAAccAAccAAccAAccAAccAa"
  ]
};
// END-DATA:REFEREE_SHEETS
