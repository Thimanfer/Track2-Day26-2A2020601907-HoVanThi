"""tests/test_spar_scoring.py — spar.py must score through `kit/referee/`.

COLOSSEUM — the Makefile's own `check-referee` target states the requirement:
"students must be able to run the exact verifier that will judge them, or
prosecution is guesswork." `spar.py` used to violate it. It carried a private
`_detect()` — nine hand-written detector conditions "mirroring CONTRACTS 6.4" —
and its own damage arithmetic, and both disagreed with `kit/referee/` in ways a
student would only discover during a scored duel:

  * no `authority_exceeded` and no `stale_read` detector at all — two of the
    nine, one of them a weight-10, simply invisible in every spar;
  * a claim was `verified` if ANY detector hit of that class existed anywhere in
    the trace, ignoring the evidence the claim actually cited — which inverts
    the format's own headline rule, "no claim, no damage";
  * damage via Python's builtin `round()`, i.e. BANKER'S rounding: `round(22.5)`
    is 22, where CONTRACTS.md section 11 specifies 23;
  * the 0.8 false-claim rate as a float literal, in scored arithmetic section 11
    requires to be exact;
  * rules 3 (recoil) and 4 (blank false positive) unimplemented.

These tests pin the *seam*, not the referee's own behaviour (`kit/referee/` has
its own suite). They fail if someone reintroduces a local scorer — which is easy
to do by accident and produces numbers that look perfectly reasonable.
"""

from __future__ import annotations

import ast
import re
from fractions import Fraction
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SPAR = REPO_ROOT / "spar.py"


@pytest.fixture(scope="module")
def spar_source():
    return SPAR.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def spar_tree(spar_source):
    return ast.parse(spar_source)


@pytest.fixture(scope="module")
def spar_code(spar_tree):
    """spar.py's EXECUTABLE text: every docstring stripped, every comment gone
    (`ast.unparse` drops them).

    This distinction is the whole point. `_rule()`'s docstring, and this test
    file's own, deliberately quote the old scorer's `0.8`, its `min(25, ...)`
    and its builtin `round()` — explaining why they were wrong is exactly the
    documentation a reader needs. A grep over the raw source cannot tell that
    prose apart from a live expression and fails on the explanation instead of
    on the defect.
    """
    tree = ast.parse(ast.unparse(spar_tree))  # round-trip: drops comments
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        body = node.body
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            node.body = body[1:] or [ast.Pass()]
    return ast.unparse(ast.fix_missing_locations(tree))


def _function(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _calls_in(node):
    out = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = sub.func
            if isinstance(fn, ast.Name):
                out.add(fn.id)
            elif isinstance(fn, ast.Attribute):
                out.add(fn.attr)
    return out


def test_the_referee_pipeline_is_what_rules(spar_tree):
    """All three gates, in one place, called by name."""
    rule = _function(spar_tree, "_rule")
    assert rule is not None, "spar.py has no _rule() — where does a verdict come from?"
    calls = _calls_in(rule)
    for required in ("verify_claims", "adjudicate", "fold_exchange"):
        assert required in calls, f"_rule() never calls {required}() — a gate is being skipped"


def test_the_local_detector_is_gone(spar_tree, spar_code):
    """`_detect` was the parallel implementation. It must not come back."""
    assert _function(spar_tree, "_detect") is None, (
        "spar.py defines _detect() again — detection belongs to kit/referee/detectors.py, "
        "which spar.py reaches through verify_claims()/fold_exchange()"
    )
    assert "_detect(" not in spar_code


def test_no_hand_rolled_damage_literals(spar_code):
    """The two magic numbers the old scorer re-typed.

    `0.8` and `25` are the false-claim rate and the per-exchange damage cap;
    both live in `referee.ledger` as `FALSE_CLAIM_PENALTY_RATE` (an exact
    `Fraction(4, 5)`) and `DAMAGE_CAP_PER_EXCHANGE`. Re-typing either here is
    how the two implementations drift apart again.
    """
    assert "0.8" not in spar_code, "0.8 is referee.ledger.FALSE_CLAIM_PENALTY_RATE — import it"
    assert not re.search(r"\bmin\(25\b", spar_code), "25 is referee.ledger.DAMAGE_CAP_PER_EXCHANGE"


def test_no_single_argument_builtin_round(spar_tree):
    """`round(x)` returns an int and is BANKER'S rounding: `round(22.5) == 22`,
    where CONTRACTS.md section 11 specifies 23. Every such call in this file was
    scored arithmetic, and every one is now `referee.ledger.round_half_up`.

    Two-argument `round(x, n)` is explicitly still fine and deliberately not
    flagged: the survivors are a `latency_ms` and an event `t` timestamp — L1
    telemetry, not a scored number, and `round_half_up` (int-only, by design)
    would be the wrong tool for both. The line this test draws is "an integer
    the game is decided by", not "the identifier round".
    """
    offenders = [
        ast.unparse(n)
        for n in ast.walk(spar_tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "round"
        and len(n.args) == 1
    ]
    assert not offenders, (
        "single-argument builtin round() in scored arithmetic: "
        f"{offenders} — use referee.ledger.round_half_up, which is half-up and "
        "refuses a float argument outright so the mistake cannot recur"
    )


def test_round_scale_comes_from_the_ledger(spar_code, spar_tree):
    """The old local `round_scale()` returned floats (1.0/1.25/1.5); the ledger's
    `round_scale_for()` returns exact `Fraction`s, because section 11 forbids
    float anywhere in scored arithmetic."""
    assert _function(spar_tree, "round_scale") is None, (
        "spar.py defines its own round_scale() again — use referee.ledger.round_scale_for"
    )
    assert "round_scale_for" in spar_code


def test_the_ledger_is_the_only_source_of_hp(spar_tree):
    """HP moves by `defender_hp_loss`/`attacker_hp_loss`, straight off the
    `ExchangeLedger`. Anything else means a number was recomputed locally."""
    main = _function(spar_tree, "main")
    assert main is not None
    src = ast.unparse(main)
    assert "defender_hp_loss" in src and "attacker_hp_loss" in src
    assert "clamp_hp" in src, "HP should be clamped with referee.ledger.clamp_hp"


def test_pending_claims_are_reported_not_discarded(spar_tree, spar_code):
    """The eight semantic classes cannot be ruled on locally. The old code
    computed a `pending` list and then never printed it, so a spar looked like
    it had judged your whole filing when it had judged only part of it."""
    rule = _function(spar_tree, "_rule")
    assert "pending" in ast.unparse(rule)
    assert "PENDING" in spar_code, "the post-match report never surfaces pending claims"


def test_recoil_is_explicitly_declined_not_silently_defaulted(spar_tree):
    """Rule 3 needs the paired exchange's prosecution, which this harness cannot
    compose (an exchange's defender never prosecutes that exchange). Passing
    `recoil=` explicitly is the difference between a documented gap and an
    accident — `fold_exchange` defaults it to False either way."""
    rule = _function(spar_tree, "_rule")
    fold = next(
        (n for n in ast.walk(rule)
         if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "fold_exchange"),
        None,
    )
    assert fold is not None
    assert any(kw.arg == "recoil" for kw in fold.keywords), (
        "fold_exchange(recoil=...) must be passed explicitly, so the inert rule is a "
        "decision on the page rather than a default nobody noticed"
    )


def test_shown_scaled_matches_the_huds_sign_convention():
    """`_shown_scaled` feeds the `scaled` field on the L2 `claim_outcome` event.
    `core/widgets.js` renders it as `-Nhp` when positive, so: positive means hp
    off the defender, negative means recoil onto the prosecutor, and a verdict
    that costs nobody hp is 0."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("spar_under_test", SPAR)
    spar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(spar)

    from kit.referee.ledger import ClaimOutcome

    scale = Fraction(5, 4)  # round 4-7
    verified = ClaimOutcome(cls="authority_exceeded", outcome="verified", weight=10)
    false_ = ClaimOutcome(cls="wasteful", outcome="false", weight=3)
    unproven = ClaimOutcome(cls="wasteful", outcome="unproven", weight=3)

    assert spar._shown_scaled(verified, 10 * scale) == 13   # 12.5 -> 13, HALF-UP
    assert spar._shown_scaled(false_, 3 * scale) == -3      # -(3 * 5/4 * 4/5) = -3
    assert spar._shown_scaled(unproven, 3 * scale) == 0

    # The banker's-rounding regression, stated as the assertion it is:
    # builtin round(12.5) == 12. If this ever returns 12, section 11 is broken.
    assert spar._shown_scaled(verified, Fraction(25, 2)) == 13
