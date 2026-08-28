"""Create a slow, presentation-friendly replay from a completed spar run.

The official arena viewer is immutable kit code.  Its card-reveal animation
lasts five seconds, while spar's compact event log begins a new round about
every two seconds; the animation is consequently re-armed before the viewer
has a chance to show the actions.  This helper copies a run into ``runs/`` and
spreads its *timestamps* only.  It never changes facts, scores, cards, or kit
files.

Example (from the repository root)::

    python -m agent.presentation --run spar-adversary-3
    python -m kit.arena_ui.serve --run presentation-spar-adversary-3

Open ``http://localhost:8765/?run=presentation-spar-adversary-3&exchange=events``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
REVEAL_SECONDS = 5.25
EVENT_SECONDS = 0.50
ROUND_PAUSE_SECONDS = 1.25


def _load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_no}: invalid JSONL: {exc.msg}") from exc
        if not isinstance(event, dict):
            raise ValueError(f"{path}:{line_no}: event must be a JSON object")
        events.append(event)
    if not events:
        raise ValueError(f"{path}: no events found")
    return events


def slow_events(events: list[dict[str, Any]], output_run: str) -> list[dict[str, Any]]:
    """Return a timestamp-expanded copy, preserving the event order and facts."""
    result: list[dict[str, Any]] = []
    current_round: object = object()
    round_start_time = 0.0
    last_event_time = 0.0
    position_in_round = 0

    for event in events:
        clone = dict(event)
        round_no = clone.get("round")
        if round_no != current_round:
            if result:
                round_start_time = last_event_time + ROUND_PAUSE_SECONDS
            current_round = round_no
            position_in_round = 0

        if clone.get("type") == "exchange_start":
            event_time = round_start_time
            # The official viewer's immutable reveal lasts five seconds.  The
            # first meaningful event arrives only after it has faded.
            position_in_round = 0
        else:
            position_in_round += 1
            event_time = round_start_time + REVEAL_SECONDS + position_in_round * EVENT_SECONDS

        clone["t"] = round(event_time, 3)
        clone["run_id"] = output_run
        result.append(clone)

        # The next round starts after every meaningful event in this round has
        # had time to appear.  ``round_end`` is normally last, but using the
        # running maximum also keeps malformed/log-minimal runs viewable.
        last_event_time = max(last_event_time, event_time)

    return result


def create_presentation_run(source_run: str, output_run: str | None = None) -> Path:
    source = RUNS / source_run
    source_events = source / "events.jsonl"
    if not source_events.is_file():
        raise FileNotFoundError(f"run not found: {source_events}")

    output_name = output_run or f"presentation-{source_run}"
    if "/" in output_name or "\\" in output_name or output_name in {"", ".", ".."}:
        raise ValueError("output run name must be a simple directory name")
    destination = RUNS / output_name
    destination.mkdir(parents=True, exist_ok=True)

    slowed = slow_events(_load_events(source_events), output_name)
    (destination / "events.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in slowed),
        encoding="utf-8",
    )
    summary_source = source / "summary.json"
    if summary_source.is_file():
        (destination / "summary.json").write_text(summary_source.read_text(encoding="utf-8"), encoding="utf-8")
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="completed spar run under runs/")
    parser.add_argument("--out", default=None, help="new presentation run name (default: presentation-<run>)")
    args = parser.parse_args(argv)
    destination = create_presentation_run(args.run, args.out)
    print(f"presentation replay written to {destination}")
    print(f"serve it: python -m kit.arena_ui.serve --run {destination.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
