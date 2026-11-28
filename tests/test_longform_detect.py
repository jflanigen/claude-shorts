"""Fixture test for longform_detect.py on F1 (skipped if the fixture is missing).

Runs the real detector (~40 s). Outputs go to pytest's tmp dir, never into the repo.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import longform_lib as L

REPO = Path(__file__).resolve().parent.parent
GOLD = json.loads((Path(__file__).parent / "fixtures_games_f1.json").read_text())

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def detection(fixtures_dir, tmp_path_factory):
    src = fixtures_dir / "bullet3_11-28_14_59.mp4"
    if not src.is_file():
        pytest.skip(f"fixture missing: {src}")
    out = tmp_path_factory.mktemp("detect")
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "longform_detect.py"), str(src),
                        "--out", str(out)], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr[-3000:]
    summary = json.loads(r.stdout)
    games = json.loads((out / "games.json").read_text())
    events = json.loads((out / "events.json").read_text())
    return out, summary, games, events


def test_three_games(detection):
    _, _, games, _ = detection
    assert len(games["games"]) == 3
    assert games["date_prefix"] == "11-28"
    assert games["mic_stream"] == 1
    assert games["duration"] == pytest.approx(381.65, abs=0.05)


def test_starts_and_popups(detection):
    _, _, games, _ = detection
    for got, want in zip(games["games"], GOLD["games"]):
        assert got["start"] == pytest.approx(want["start"], abs=0.25)
        assert got["popup"] == pytest.approx(want["popup"], abs=0.25)
        # Claude's fields start out null
        for k in ("time_control", "elo_before", "result", "elo_after", "aborted"):
            assert got[k] is None


def test_vad_near_game_ends(detection):
    _, _, _, events = detection
    speech = events["speech"]
    for a, b in GOLD["golden_speech_near_ends"]:
        best = min(speech, key=lambda r: abs(r[0] - a) + abs(r[1] - b))
        assert best[0] == pytest.approx(a, abs=0.3) and best[1] == pytest.approx(b, abs=0.3)


def test_move_gaps_under_dead_air(detection):
    _, _, games, events = detection
    moves = events["moves"]
    for g in games["games"]:
        pts = [g["start"]] + [m for m in moves if g["start"] <= m <= g["popup"]] + [g["popup"]]
        assert max(b - a for a, b in zip(pts, pts[1:])) < L.DEAD_AIR
        assert g["move_events"] >= L.MIN_MOVES_FOR_REAL_GAME


def test_end_rule_on_detected_data(detection):
    _, _, games, events = detection
    gs = games["games"]
    want = [147.57, 242.06, 380.43]
    for i, g in enumerate(gs):
        nxt = gs[i + 1]["start"] if i + 1 < len(gs) else games["duration"]
        assert L.game_end(g["popup"], events["speech"], nxt, games["duration"]) == \
            pytest.approx(want[i], abs=0.3)


def test_review_pngs(detection):
    import cv2
    out, _, games, _ = detection
    start_h = L.TOP_BAR[3] + L.BOTTOM_BAR[3]
    for g in games["games"]:
        s = cv2.imread(str(out / g["review_start_png"]))
        e = cv2.imread(str(out / g["review_end_png"]))
        assert s.shape == (start_h, L.TOP_BAR[2], 3)
        assert e.shape == (L.POPUP_CROP[3], L.POPUP_CROP[2], 3)
    c = cv2.imread(str(out / "review" / "contact.png"))
    assert c is not None and c.shape[1] == 8 * 270
