import json
from pathlib import Path

import pytest

import longform_lib as L

HERE = Path(__file__).resolve().parent
F1 = json.loads((HERE / "fixtures_games_f1.json").read_text())
SPEECH = F1["golden_speech_near_ends"]
DUR = F1["duration"]

F1_DESCRIPTION = """Bullet Road to 2000 – Ep. 1 | 1564 → 1562

0:00 Game 1 – Loss
2:26 Game 2 – Draw
4:03 Game 3 – Win

YouTube: youtube.com/@bink425
Instagram: instagram.com/bink425
TikTok: tiktok.com/@bink425chess"""


# ---------------------------------------------------------------- game_end
@pytest.mark.parametrize("popup,next_start,expected", [
    (142.40, 147.72, 147.57),
    (234.50, 243.25, 242.06),
    (373.10, DUR, 380.43),
])
def test_game_end_f1(popup, next_start, expected):
    assert L.game_end(popup, SPEECH, next_start, DUR) == pytest.approx(expected, abs=1e-6)


def test_game_end_no_speech():
    assert L.game_end(100.0, [[50, 60], [103, 110]], 200, 300) == pytest.approx(99.90)


def test_game_end_no_popup():
    assert L.game_end(None, SPEECH, DUR, DUR) == pytest.approx(DUR - 0.05)


def test_game_end_no_popup_next_game_starts():
    assert L.game_end(None, [], 150.0, 300.0) == pytest.approx(149.95)


def test_game_end_capped_at_next_start():
    assert L.game_end(100.0, [[100.5, 120.0]], 110.0, 300) == pytest.approx(109.95)


def test_game_end_capped_at_max_extend():
    speech = [[100.5 + 2 * i, 101.8 + 2 * i] for i in range(30)]  # continuous chatter
    assert L.game_end(100.0, speech, 500, 600) == pytest.approx(130.0)


def test_game_end_speech_in_progress_at_popup():
    assert L.game_end(100.0, [[98.0, 101.0]], 200, 300) == pytest.approx(101.3)


# ---------------------------------------------------------------- trim_dead_air
def test_trim_two_gaps():
    assert L.trim_dead_air(0, 60, [5, 30], []) == [[0, 6], [29, 31], [59, 60]]


def test_trim_speech_interval():
    assert L.trim_dead_air(0, 40, [2, 4, 6], [[8, 20]]) == [[0, 21], [39, 40]]


def test_trim_none():
    assert L.trim_dead_air(0, 30, list(range(1, 30, 2)), []) == [[0, 30]]


# ---------------------------------------------------------------- classify / series
@pytest.mark.parametrize("tc,t", [("1:00", "bullet"), ("3:00", "blitz"), ("5:00", "blitz"),
                                  ("10:00", "rapid"), ("30:00", "rapid")])
def test_classify(tc, t):
    assert L.classify(tc) == t


@pytest.mark.parametrize("bad", ["abc", "1:7", "", "1.00"])
def test_classify_invalid(bad):
    with pytest.raises(ValueError):
        L.classify(bad)


def test_series_majority_mixed():
    assert L.series_type(["bullet", "bullet", "blitz"]) == ("bullet", True)


def test_series_tie_first_game():
    assert L.series_type(["blitz", "bullet"]) == ("blitz", True)
    assert L.series_type(["rapid"]) == ("rapid", False)


# ---------------------------------------------------------------- naming
def test_episode_number_per_type(tmp_path):
    assert L.episode_number(tmp_path, "bullet") == 1
    (tmp_path / "RT2K_BULLET_1.mp4").write_bytes(b"")
    (tmp_path / "RT2K_BULLET_2.txt").write_bytes(b"")  # a leftover .txt still reserves it
    (tmp_path / "RT2K_BLITZ_7.mp4").write_bytes(b"")
    (tmp_path / "11-28_bullet_09.mp4").write_bytes(b"")  # legacy name ignored
    assert L.episode_number(tmp_path, "bullet") == 3
    assert L.episode_number(tmp_path, "blitz") == 8
    assert L.episode_number(tmp_path, "rapid") == 1


def test_episode_number_missing_dir(tmp_path):
    assert L.episode_number(tmp_path / "nope", "rapid") == 1


def test_output_stem():
    assert L.output_stem("bullet", 1) == "RT2K_BULLET_1"
    assert L.output_stem("rapid", 12) == "RT2K_RAPID_12"


def test_date_prefix():
    assert L.date_prefix_from_name("11-28_14_59.mp4") == "11-28"
    assert L.date_prefix_from_name("/x/bullet3_11-28_14_59.mp4") == "11-28"
    import datetime as dt
    assert L.date_prefix_from_name("session.mp4", dt.date(2026, 3, 9)) == "03-09"


# ---------------------------------------------------------------- meter
@pytest.mark.parametrize("elo,fill", [(1564, 0.564), (1647, 0.647), (900, 0.0), (2100, 1.0)])
def test_meter_fill(elo, fill):
    assert L.meter_fill(elo) == pytest.approx(fill)


# ---------------------------------------------------------------- timeline / chapters
def _f1_events():
    # moves every 2 s across the recording (F1 has no in-game gap > 6.5 s)
    return {"moves": [round(0.5 + 2 * i, 2) for i in range(int(DUR // 2))], "speech": SPEECH}


def test_f1_timeline(tmp_path):
    tl = L.build_timeline(F1, _f1_events(), tmp_path)
    assert tl["series_type"] == "bullet"
    assert tl["mixed_types"] is False
    assert tl["episode"] == 1
    assert tl["final_elo"] == 1562
    assert tl["output_mp4"] == str(tmp_path / "bullet" / "RT2K_BULLET_1.mp4")
    assert tl["output_txt"] == str(tmp_path / "bullet" / "RT2K_BULLET_1.txt")
    kinds = [p["kind"] for p in tl["pieces"]]
    assert kinds == ["title", "game", "title", "game", "title", "game", "outro"]
    games = [p for p in tl["pieces"] if p["kind"] == "game"]
    assert [(g["src_start"], g["src_end"]) for g in games] == [
        (4.17, 147.57), (147.72, 242.06), (243.25, 380.43)]
    assert [g["elo"] for g in games] == [1564, 1554, 1554]
    assert tl["pieces"][-1]["elo"] == 1562
    assert tl["expected_duration"] == pytest.approx(398.92, abs=1e-6)
    assert tl["dead_air_cuts"] == []


def test_f1_chapters(tmp_path):
    tl = L.build_timeline(F1, _f1_events(), tmp_path)
    lines = [f"{L.fmt_ts(c['t'])} {c['label']}" for c in tl["chapters"]]
    assert lines == ["0:00 Game 1 – Loss", "2:26 Game 2 – Draw", "4:03 Game 3 – Win"]


def test_f1_description(tmp_path):
    tl = L.build_timeline(F1, _f1_events(), tmp_path)
    assert tl["description"] == F1_DESCRIPTION


def test_chapters_need_three_games():
    pieces = [{"kind": "title", "game_index": 1, "duration": 3.0},
              {"kind": "game", "game_index": 1, "src_start": 0, "src_end": 100},
              {"kind": "title", "game_index": 2, "duration": 3.0},
              {"kind": "game", "game_index": 2, "src_start": 100, "src_end": 200},
              {"kind": "outro", "duration": 15.0}]
    assert L.chapters(pieces, {1: "win", 2: "loss"}) == []


def test_description_without_chapters():
    d = L.description("blitz", 4, 1600, 1610, [])
    assert d.startswith("Blitz Road to 2000 – Ep. 4 | 1600 → 1610\n\nYouTube:")


def test_fmt_ts():
    assert L.fmt_ts(0) == "0:00"
    assert L.fmt_ts(146.4) == "2:26"
    assert L.fmt_ts(3725.9) == "1:02:05"


def test_aborted_dropped(tmp_path):
    doc = json.loads(json.dumps(F1))
    doc["games"][1]["aborted"] = True
    tl = L.build_timeline(doc, _f1_events(), tmp_path)
    assert [p["label"] for p in tl["pieces"] if p["kind"] == "title"] == ["GAME 1", "GAME 2"]
    assert tl["dropped_games"] == [{"n": 2, "reason": "marked aborted"}]
    # game 1 still ends before the (aborted) game 2 start
    assert tl["pieces"][1]["src_end"] == pytest.approx(147.57)


def test_few_moves_treated_as_aborted():
    assert L.is_aborted({"move_events": 2, "aborted": None})[0] is True
    assert L.is_aborted({"move_events": 2, "aborted": False})[0] is False
    assert L.is_aborted({"move_events": 40, "aborted": None})[0] is False


def test_parse_override():
    assert L.parse_override("game 2: 2:27-3:54") == (2, 147.0, 234.0)
    assert L.parse_override("Game 1: 4.2-142") == (1, 4.2, 142.0)
    with pytest.raises(ValueError):
        L.parse_override("g2 2:27")


# ---------------------------------------------------------------- detection helpers
def test_merge_events():
    assert L.merge_events([1.0, 1.1, 1.2, 1.3, 3.0, 3.5, 4.0]) == [1.0, 3.0, 3.5, 4.0]


def test_starting_occupancy():
    occ = [[r in (0, 1, 6, 7)] * 8 for r in range(8)]
    assert L.is_starting_occupancy(occ)
    occ[1][4] = False
    occ[3][4] = True
    assert not L.is_starting_occupancy(occ)


def _samples(spec):
    """spec: list of (t0, t1, init, lit, green) → 10 Hz samples."""
    out = []
    for t0, t1, init, lit, green in spec:
        t = t0
        while t < t1 - 1e-9:
            out.append({"t": round(t, 2), "init": init, "lit": lit, "green": green})
            t += 0.1
    return out


def test_detect_games_decoys():
    s = _samples([
        (0.0, 1.5, False, False, 0.017),   # lobby green
        (1.5, 4.2, True, False, 0.0),      # seeking opponent: INIT without LIT
        (4.2, 6.0, True, True, 0.0),       # game 1 starts
        (6.0, 140.0, False, True, 0.0),
        (140.0, 145.0, False, False, 0.05),  # popup
        (145.0, 147.7, True, False, 0.0),
        (147.7, 148.0, True, True, 0.0),   # game 2
        (148.0, 148.2, False, True, 0.05),  # early green blip (< 5 s)
        (148.2, 200.0, False, True, 0.0),
        (200.0, 200.2, False, True, 0.05),  # 2-sample blip: not persistent
        (200.2, 230.0, False, True, 0.0),
    ])
    g = L.detect_games(s)
    assert g == [{"start": 4.2, "popup": 140.0}, {"start": 147.7, "popup": None}]


def test_detect_games_popupless_requeue():
    s = _samples([
        (0.0, 2.0, True, True, 0.0),
        (2.0, 50.0, False, True, 0.0),
        (50.0, 52.0, True, True, 0.0),     # new game with no popup in between
        (52.0, 90.0, False, True, 0.0),
        (90.0, 91.0, False, False, 0.1),
    ])
    assert L.detect_games(s) == [{"start": 0.0, "popup": None}, {"start": 50.0, "popup": 90.0}]
