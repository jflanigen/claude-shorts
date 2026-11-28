"""CLI-level tests for longform_plan.py and the pure parts of longform_compose.py (no media)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
F1 = REPO / "tests" / "fixtures_games_f1.json"


def _events(tmp_path):
    doc = json.loads(F1.read_text())
    ev = {"moves": [round(0.5 + 2 * i, 2) for i in range(190)], "speech": doc["golden_speech_near_ends"]}
    p = tmp_path / "events.json"
    p.write_text(json.dumps(ev))
    return p


def _plan(tmp_path, *extra):
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "longform_plan.py"), "--games", str(F1),
                        "--events", str(_events(tmp_path)), "--long-root", str(tmp_path / "long"),
                        "--out", str(tmp_path / "timeline.json"), *extra],
                       capture_output=True, text=True)
    return r, json.loads(r.stdout)


def test_plan_cli_f1(tmp_path):
    r, out = _plan(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert out["output_mp4"].endswith("long/bullet/11-28_bullet_01.mp4")
    assert out["expected_duration"] == pytest.approx(398.92, abs=0.01)
    assert out["chapters"] == ["0:00 Game 1 – Loss", "2:26 Game 2 – Draw", "4:03 Game 3 – Win"]
    tl = json.loads((tmp_path / "timeline.json").read_text())
    assert [p["kind"] for p in tl["pieces"]][-1] == "outro"


def test_plan_cli_override(tmp_path):
    r, out = _plan(tmp_path, "--override", "game 2: 2:30-3:50")
    assert r.returncode == 0, r.stdout
    g2 = out["games"][1]
    assert g2["src_start"] == pytest.approx(150.0)
    # popup = 230 → speech at 235.48 is beyond the 2 s grace, so end = 230 - 0.10
    assert g2["src_end"] == pytest.approx(229.9)
    assert out["games"][0]["src_end"] == pytest.approx(147.57)


def test_plan_cli_bad_override(tmp_path):
    r, out = _plan(tmp_path, "--override", "second game from 2:30")
    assert r.returncode != 0 and "error" in out


def test_rounded_mask(tmp_path):
    sys.path.insert(0, str(REPO / "scripts"))
    import cv2
    import longform_compose as C

    p = tmp_path / "m.png"
    C.rounded_mask(884, 1031, 14, p)
    m = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
    assert m.shape == (1031, 884)
    assert m[0, 0] == 0 and m[-1, -1] == 0          # corners cut
    assert m[515, 442] == 255 and m[0, 442] == 255  # interior and straight edges solid
    assert 0 < m[2, 6] < 255 or m[3, 3] < 255        # anti-aliased arc
