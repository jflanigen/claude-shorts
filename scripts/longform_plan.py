#!/usr/bin/env python3
"""Plan the long-form timeline (long-form mode, step 3).

Usage:
    python3 longform_plan.py --games games.json --events events.json --input INPUT \
        [--long-root "~/Documents/!content/!long/road-to-2k"] [--out timeline.json] \
        [--override "game 2: 2:27-3:54" ...]

Applies the game-end rule (speech extension), dead-air trimming, series type, output
naming/episode, chapters and the description text. Writes timeline.json and prints a JSON
summary on stdout. games.json must already contain Claude's fields (elo, time control,
result, aborted). Overrides replace a game's start and set its popup to the given end
(the speech-extension rule still applies); a game number past the last detected game adds
a new manual game.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longform_lib as L  # noqa: E402

DEFAULT_LONG_ROOT = "~/Documents/!content/!long/road-to-2k"


def fail(msg, **extra):
    print(json.dumps({"error": msg, **extra}))
    sys.exit(1)


def apply_overrides(doc: dict, overrides: list[str]) -> list[dict]:
    applied = []
    for o in overrides:
        n, a, b = L.parse_override(o)
        if b <= a:
            raise ValueError(f"override {o!r}: end must be after start")
        game = next((g for g in doc["games"] if g.get("n") == n), None)
        if game is None:
            game = {"n": n, "move_events": None, "review_start_png": None, "review_end_png": None,
                    "time_control": None, "elo_before": None, "result": None, "result_detail": None,
                    "elo_after": None, "aborted": False}
            doc["games"].append(game)
        game["start"], game["popup"] = round(a, 3), round(b, 3)
        game["override"] = o
        if game.get("aborted") is None:
            game["aborted"] = False  # the user named this game explicitly
        applied.append({"n": n, "start": a, "end": b})
    doc["games"].sort(key=lambda g: g["start"])
    return applied


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", required=True)
    ap.add_argument("--events", required=True)
    ap.add_argument("--input", help="source recording (sanity check only)")
    ap.add_argument("--long-root", default=DEFAULT_LONG_ROOT)
    ap.add_argument("--out", help="timeline.json path (default: next to games.json)")
    ap.add_argument("--override", action="append", default=[], help="'game N: M:SS-M:SS'")
    args = ap.parse_args()

    try:
        doc = json.loads(Path(args.games).read_text())
        events = json.loads(Path(args.events).read_text())
    except (OSError, json.JSONDecodeError) as e:
        fail(f"cannot read inputs: {e}")
    if args.input:
        src = Path(args.input).resolve()
        if not src.is_file():
            fail(f"input not found: {src}")
        doc["input"] = str(src)

    try:
        applied = apply_overrides(doc, args.override)
    except ValueError as e:
        fail(str(e))

    missing = [g["n"] for g in doc["games"]
               if g.get("aborted") is not True and g.get("elo_before") is None]
    try:
        tl = L.build_timeline(doc, events, args.long_root)
    except (ValueError, KeyError) as e:
        fail(f"cannot build timeline: {e}")
    if missing:
        tl["warnings"].append(f"games {missing} have no elo_before; Claude should read the review PNGs")
    tl["overrides"] = applied

    out = Path(args.out) if args.out else Path(args.games).with_name("timeline.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tl, indent=2, ensure_ascii=False))

    print(json.dumps({
        "action": "longform_plan", "timeline_json": str(out),
        "series_type": tl["series_type"], "episode": tl["episode"],
        "output_mp4": tl["output_mp4"], "expected_duration": tl["expected_duration"],
        "expected_duration_hms": L.fmt_ts(tl["expected_duration"]),
        "games": [{"game_index": p["game_index"], "src_start": p["src_start"], "src_end": p["src_end"]}
                  for p in tl["pieces"] if p["kind"] == "game"],
        "chapters": [f"{L.fmt_ts(c['t'])} {c['label']}" for c in tl["chapters"]],
        "dead_air_cuts": tl["dead_air_cuts"], "dropped_games": tl["dropped_games"],
        "warnings": tl["warnings"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
