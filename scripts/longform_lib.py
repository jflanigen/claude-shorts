"""Pure functions and constants for the Road to 2000 long-form (YouTube) mode.

Everything in here is free of I/O except the small filesystem helpers for output naming
(`next_output_name`, `episode_number`), so it can be unit-tested without media.

Layout rectangles are duplicated from `remotion/src/longform/theme.ts`, which is the source
of truth for the TS side. Keep the two in sync.
"""
from __future__ import annotations

import datetime as _dt
import math
import re
from collections import Counter
from pathlib import Path
from typing import Iterable, Sequence

# --------------------------------------------------------------------------------------
# Source layout (1080x1920 OBS recording), source pixels: (x, y, w, h)
# --------------------------------------------------------------------------------------
SRC_W, SRC_H = 1080, 1920
GAME_CROP = (44, 64, 1000, 1166)          # name bars + clocks + board
BOARD = (50, 157, 983, 983)               # 8x8 board, squares 122.875 px
SQUARE = BOARD[2] / 8.0
TOP_CLOCK = (830, 82, 200, 56)
BOTTOM_CLOCK = (830, 1160, 200, 56)
TOP_BAR = (40, 60, 1020, 90)
BOTTOM_BAR = (40, 1145, 1020, 85)
POPUP_CROP = (200, 255, 700, 660)      # plan said (200,300,700,600); taller so the result title fits
POPUP_REVIEW_DELAY = 2.5                # plan said +1.0 s; the rating counter is still animating then
CAM_CROP = (0, 1248, 1080, 608)

# --------------------------------------------------------------------------------------
# Output layout (1920x1080) — mirrors remotion/src/longform/theme.ts
# --------------------------------------------------------------------------------------
OUT_W, OUT_H, OUT_FPS = 1920, 1080, 60
GAME_WIN = (48, 24, 884, 1031)            # radius 14
GAME_RADIUS = 14
CAM_WIN = (1068, 262, 760, 428)           # radius 20
CAM_RADIUS = 20

# --------------------------------------------------------------------------------------
# Detection thresholds (measured on fixture F1, see README "Implementation notes")
# --------------------------------------------------------------------------------------
SAMPLE_HZ = 10
OCC_STD_THRESHOLD = 50.0                  # occupied square if inner-crop BGR std > 50
LIT_MEAN_THRESHOLD = 200.0                # clock box lit if mean BGR > 200
GREEN_FRACTION_THRESHOLD = 0.01           # popup "Game Review" button
GREEN_HSV = ((35, 90, 120), (50, 255, 255))  # lower/upper (H, S, V); S>90, V>120
POPUP_MIN_AFTER_START = 5.0
POPUP_MIN_SAMPLES = 3
MOVE_DIFF_PIXEL = 25
MOVE_DIFF_FRACTION = 0.01
MOVE_MERGE_WINDOW = 0.4
MOVE_DOWNSCALE = 246
MIN_MOVES_FOR_REAL_GAME = 4

VAD_MIN_SILENCE_MS = 500
VAD_SPEECH_PAD_MS = 100

# --------------------------------------------------------------------------------------
# Timeline rules
# --------------------------------------------------------------------------------------
GRACE = 2.0
MAX_GAP = 1.5
PAD = 0.3
PRE_POPUP = 0.10
MAX_EXTEND = 30.0
END_EPS = 0.05

DEAD_AIR = 10.0
DEAD_AIR_KEEP = 1.0
MIN_KEPT = 0.5
MERGE_KEPT = 0.2

TITLE_SECONDS = 3.0
OUTRO_SECONDS = 15.0

SERIES_TITLE = "Road to 2000"
SERIES_SLUG = "RT2K"
SOCIALS = [
    ("YouTube", "youtube.com/@bink425"),
    ("Instagram", "instagram.com/bink425"),
    ("TikTok", "tiktok.com/@bink425chess"),
]
TYPES = ("bullet", "blitz", "rapid")

STARTING_ROWS = (0, 1, 6, 7)


# --------------------------------------------------------------------------------------
# Detection helpers (pure)
# --------------------------------------------------------------------------------------
def is_starting_occupancy(occ: Sequence[Sequence[bool]]) -> bool:
    """True if the 8x8 occupancy grid equals the starting pattern (rows 0,1,6,7 full)."""
    for r in range(8):
        want = r in STARTING_ROWS
        for c in range(8):
            if bool(occ[r][c]) != want:
                return False
    return True


def merge_events(times: Iterable[float], window: float = MOVE_MERGE_WINDOW) -> list[float]:
    """Merge sample times closer than `window` (chained) into single events at the first time."""
    out: list[float] = []
    last = None
    for t in sorted(times):
        if last is None or t - last > window + 1e-9:
            out.append(round(t, 3))
        last = t
    return out


def detect_games(samples: Sequence[dict]) -> list[dict]:
    """Run the game state machine over 10 Hz samples.

    Each sample is a dict with keys `t`, `init` (starting occupancy), `lit` (a clock box
    is lit) and `green` (popup green fraction). Returns [{"start", "popup"}...].

    A game also closes without a popup (popup=None) when a *new* game starts: the
    starting position reappears with a lit clock after the board had left the starting
    position. This covers resign-and-requeue sessions with no visible popup.
    """
    games: list[dict] = []
    state = "IDLE"
    start = None
    left_init = False
    run_start = None
    run_len = 0
    for s in samples:
        t, init, lit, green = s["t"], s["init"], s["lit"], s["green"]
        if state == "IDLE":
            if init and lit:
                start, state, left_init, run_start, run_len = t, "IN_GAME", False, None, 0
            continue
        # IN_GAME
        if not init:
            left_init = True
        if left_init and init and lit and t >= start + POPUP_MIN_AFTER_START:
            games.append({"start": round(start, 3), "popup": None})
            start, left_init, run_start, run_len = t, False, None, 0
            continue
        if t >= start + POPUP_MIN_AFTER_START and green > GREEN_FRACTION_THRESHOLD:
            if run_len == 0:
                run_start = t
            run_len += 1
            if run_len >= POPUP_MIN_SAMPLES:
                games.append({"start": round(start, 3), "popup": round(run_start, 3)})
                state, start, run_start, run_len = "IDLE", None, None, 0
        else:
            run_len, run_start = 0, None
    if state == "IN_GAME":
        games.append({"start": round(start, 3), "popup": None})
    return games


# --------------------------------------------------------------------------------------
# Timeline rules
# --------------------------------------------------------------------------------------
def game_end(popup: float | None, speech: Sequence[Sequence[float]], next_start: float,
             duration: float) -> float:
    """End of a game in source seconds (see plan §6.3).

    No popup: the game runs up to the next game's start (or the recording's end).
    Otherwise it ends just before the popup, extended through speech that is in progress
    at the popup or starts within GRACE seconds of it.
    """
    if popup is None:
        return round(min(next_start, duration) - END_EPS, 3)
    regions = sorted((float(a), float(b)) for a, b in speech)
    idx = None
    for i, (a, b) in enumerate(regions):
        if b > popup and a <= popup + GRACE:
            idx = i
            break
    if idx is None:
        return round(popup - PRE_POPUP, 3)
    run_end = regions[idx][1]
    for a, b in regions[idx + 1:]:
        if a - run_end < MAX_GAP:
            run_end = max(run_end, b)
        else:
            break
    return round(min(run_end + PAD, next_start - END_EPS, popup + MAX_EXTEND,
                     duration - END_EPS), 3)


def trim_dead_air(start: float, end: float, moves: Sequence[float],
                  speech: Sequence[Sequence[float]], max_gap: float = DEAD_AIR,
                  keep: float = DEAD_AIR_KEEP) -> list[list[float]]:
    """Kept sub-ranges of [start, end] after cutting gaps > max_gap with no moves/speech."""
    acts: list[tuple[float, float]] = [(start, start)]
    acts += [(m, m) for m in moves if start <= m <= end]
    for a, b in speech:
        if b >= start and a <= end:
            acts.append((max(a, start), min(b, end)))
    acts.append((end, end))
    acts.sort()

    cuts: list[tuple[float, float]] = []
    cur_end = acts[0][1]
    for a, b in acts[1:]:
        if a - cur_end > max_gap:
            cuts.append((cur_end + keep, a - keep))
        cur_end = max(cur_end, b)

    kept: list[list[float]] = []
    pos = start
    for ca, cb in cuts:
        kept.append([pos, ca])
        pos = cb
    kept.append([pos, end])

    kept = [k for k in kept if k[1] - k[0] >= MIN_KEPT]
    merged: list[list[float]] = []
    for k in kept:
        if merged and k[0] - merged[-1][1] < MERGE_KEPT:
            merged[-1][1] = k[1]
        else:
            merged.append(list(k))
    return [[round(a, 3), round(b, 3)] for a, b in merged]


# --------------------------------------------------------------------------------------
# Classification, naming, meter, chapters, description
# --------------------------------------------------------------------------------------
_TC_RE = re.compile(r"^\s*(\d{1,3}):([0-5]\d)(?:\s*\|\s*\d+)?\s*$")


def parse_time_control(tc: str) -> int:
    """'1:00' -> 60 seconds. A '| 2' increment suffix is tolerated and ignored."""
    m = _TC_RE.match(str(tc))
    if not m:
        raise ValueError(f"invalid time control: {tc!r}")
    return int(m.group(1)) * 60 + int(m.group(2))


def classify(time_control: str) -> str:
    base = parse_time_control(time_control)
    if base < 180:
        return "bullet"
    if base < 600:
        return "blitz"
    return "rapid"


def series_type(types: Sequence[str]) -> tuple[str, bool]:
    """Majority type (ties → the first game's type) and whether the types were mixed."""
    if not types:
        raise ValueError("no games")
    counts = Counter(types)
    best = max(counts.values())
    leaders = [t for t in counts if counts[t] == best]
    winner = types[0] if types[0] in leaders else leaders[0]
    return winner, len(counts) > 1


def episode_number(out_dir: str | Path, gtype: str) -> int:
    """Next episode for a series type: one past the highest 'RT2K_<TYPE>_<N>' in out_dir.

    Looks at any file with that stem (mp4/txt), so a leftover .txt still reserves the number.
    Legacy date-named files (e.g. '11-28_bullet_01.mp4') are ignored.
    """
    pat = re.compile(rf"^{SERIES_SLUG}_{re.escape(gtype)}_(\d+)\.", re.IGNORECASE)
    highest = 0
    d = Path(out_dir)
    if d.is_dir():
        for p in d.iterdir():
            m = pat.match(p.name)
            if m:
                highest = max(highest, int(m.group(1)))
    return highest + 1


def output_stem(gtype: str, episode: int) -> str:
    """'RT2K_BULLET_1' (no zero padding)."""
    return f"{SERIES_SLUG}_{gtype.upper()}_{episode}"


def meter_fill(elo: float | None) -> float:
    if elo is None:
        return 0.0
    return max(0.0, min(1.0, (float(elo) - 1000.0) / 1000.0))


def fmt_ts(t: float) -> str:
    s = int(math.floor(t + 1e-6))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def parse_ts(s: str) -> float:
    """'2:27' / '1:02:27' / '147.5' -> seconds."""
    s = s.strip()
    if ":" not in s:
        return float(s)
    parts = [float(p) for p in s.split(":")]
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


_OVERRIDE_RE = re.compile(r"^\s*game\s+(\d+)\s*:\s*([\d:.]+)\s*-\s*([\d:.]+)\s*$", re.I)


def parse_override(text: str) -> tuple[int, float, float]:
    """'game 2: 2:27-3:54' -> (2, 147.0, 234.0)."""
    m = _OVERRIDE_RE.match(text)
    if not m:
        raise ValueError(f"invalid override: {text!r} (expected 'game N: M:SS-M:SS')")
    return int(m.group(1)), parse_ts(m.group(2)), parse_ts(m.group(3))


RESULT_LABEL = {"win": "Win", "loss": "Loss", "draw": "Draw"}


def chapters(pieces: Sequence[dict], results: dict[int, str]) -> list[dict]:
    """Chapter list (start of each game's title card) or [] if YouTube's rules fail."""
    t = 0.0
    marks: list[dict] = []
    for p in pieces:
        if p["kind"] == "title":
            res = RESULT_LABEL.get((results.get(p["game_index"]) or "").lower(), "")
            label = f"Game {p['game_index']}" + (f" – {res}" if res else "")
            marks.append({"t": round(t, 3), "label": label})
        t += piece_duration(p)
    total = t
    if len(marks) < 3:
        return []
    bounds = [m["t"] for m in marks] + [total]
    if any(b - a < 10.0 for a, b in zip(bounds, bounds[1:])):
        return []
    return marks


def piece_duration(p: dict) -> float:
    if p["kind"] == "game":
        return float(p["src_end"]) - float(p["src_start"])
    return float(p["duration"])


def description(gtype: str, episode: int, first_elo: int | None, final_elo: int | None,
                chaps: Sequence[dict]) -> str:
    head = f"{gtype.capitalize()} {SERIES_TITLE} – Ep. {episode} | {first_elo} → {final_elo}"
    blocks = [head]
    if chaps:
        blocks.append("\n".join(f"{fmt_ts(c['t'])} {c['label']}" for c in chaps))
    blocks.append("\n".join(f"{name}: {url}" for name, url in SOCIALS))
    return "\n\n".join(blocks)


_DATE_RE = (re.compile(r"(?:^|[_\-\s])(\d{2}-\d{2})_\d{2}_\d{2}"), re.compile(r"^(\d{2}-\d{2})"))


def date_prefix_from_name(name: str, today: _dt.date | None = None) -> str:
    """MM-DD from a recording name like '11-28_14_59.mp4' (also 'bullet3_11-28_14_59.mp4')."""
    base = Path(name).name
    for rx in _DATE_RE:
        m = rx.search(base)
        if m:
            return m.group(1)
    return (today or _dt.date.today()).strftime("%m-%d")


def is_aborted(game: dict) -> tuple[bool, str]:
    """Whether a game is dropped, and why. Claude's explicit `aborted` wins."""
    if game.get("aborted") is True:
        return True, "marked aborted"
    if game.get("aborted") is False:
        return False, ""
    if (game.get("move_events") or 0) < MIN_MOVES_FOR_REAL_GAME:
        return True, f"fewer than {MIN_MOVES_FOR_REAL_GAME} move events"
    return False, ""


def build_timeline(games_doc: dict, events: dict, long_root: str | Path) -> dict:
    """Assemble timeline.json content from completed games.json + events.json."""
    duration = float(games_doc["duration"])
    moves = events.get("moves", [])
    speech = events.get("speech", [])
    all_games = sorted(games_doc["games"], key=lambda g: g["start"])
    warnings: list[str] = []
    dropped: list[dict] = []

    kept_games = []
    for g in all_games:
        ab, why = is_aborted(g)
        if ab:
            dropped.append({"n": g.get("n"), "reason": why})
            warnings.append(f"game {g.get('n')} dropped: {why}")
        else:
            kept_games.append(g)
    if not kept_games:
        raise ValueError("no non-aborted games to build a timeline from")

    types = []
    for g in kept_games:
        try:
            types.append(classify(g["time_control"]))
        except (ValueError, KeyError, TypeError):
            warnings.append(f"game {g.get('n')}: missing/invalid time_control "
                            f"{g.get('time_control')!r}; assuming bullet")
            types.append("bullet")
    gtype, mixed = series_type(types)
    if mixed:
        warnings.append(f"mixed game types {types}; using majority type '{gtype}'")

    type_dir = Path(long_root).expanduser() / gtype
    episode = episode_number(type_dir, gtype)
    stem = output_stem(gtype, episode)

    pieces: list[dict] = []
    results: dict[int, str] = {}
    cuts_report = []
    for i, g in enumerate(kept_games, start=1):
        # next start = next game in the *recording* (aborted games included)
        later = [x["start"] for x in all_games if x["start"] > g["start"]]
        next_start = min(later) if later else duration
        end = game_end(g.get("popup"), speech, next_start, duration)
        start = float(g["start"])
        if end <= start:
            raise ValueError(f"game {g.get('n')}: end {end} <= start {start}")
        kept = trim_dead_air(start, end, moves, speech)
        if len(kept) > 1:
            cuts_report.append({"game_index": i, "kept": kept})
        elo = g.get("elo_before")
        results[i] = g.get("result") or ""
        pieces.append({"kind": "title", "game_index": i, "elo": elo, "label": f"GAME {i}",
                       "series_type": gtype, "episode": episode, "duration": TITLE_SECONDS})
        for a, b in kept:
            pieces.append({"kind": "game", "game_index": i, "src_start": a, "src_end": b,
                           "elo": elo})
    last = kept_games[-1]
    final_elo = last.get("elo_after") if last.get("elo_after") is not None else last.get("elo_before")
    pieces.append({"kind": "outro", "elo": final_elo, "episode": episode,
                   "series_type": gtype, "duration": OUTRO_SECONDS})

    chaps = chapters(pieces, results)
    desc = description(gtype, episode, kept_games[0].get("elo_before"), final_elo, chaps)
    expected = round(sum(piece_duration(p) for p in pieces), 3)

    return {
        "input": games_doc.get("input"),
        "series_type": gtype,
        "series_title": SERIES_TITLE,
        "mixed_types": mixed,
        "output_mp4": str(type_dir / f"{stem}.mp4"),
        "output_txt": str(type_dir / f"{stem}.txt"),
        "episode": episode,
        "final_elo": final_elo,
        "pieces": pieces,
        "chapters": chaps,
        "description": desc,
        "expected_duration": expected,
        "dead_air_cuts": cuts_report,
        "dropped_games": dropped,
        "warnings": warnings,
    }
