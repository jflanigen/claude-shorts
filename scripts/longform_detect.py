#!/usr/bin/env python3
"""Detect chess games in a vertical Road to 2000 recording (long-form mode, step 1).

Usage:
    python3 longform_detect.py INPUT --out $SHORTS_TMP/longform/ [--mic-stream N]

Writes into --out:
    games.json    auto-detected games (Claude fills elo/time_control/result/aborted)
    events.json   {"moves": [...], "speech": [[a, b], ...]}
    review/game_N_start.png, review/game_N_end.png, review/contact.png

Prints one JSON summary object on stdout; progress lines go to stderr. No network access.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longform_lib as L  # noqa: E402


def log(**kw):
    print(json.dumps(kw), file=sys.stderr, flush=True)


def fail(msg, **extra):
    print(json.dumps({"error": msg, **extra}))
    sys.exit(1)


def crop(img, rect):
    x, y, w, h = rect
    return img[y:y + h, x:x + w]


# ------------------------------------------------------------------ per-frame features
_SQ = L.SQUARE
_BX, _BY = L.BOARD[0], L.BOARD[1]
_INNER = [(int(round(_BX + c * _SQ + 0.2 * _SQ)), int(round(_BX + c * _SQ + 0.8 * _SQ))) for c in range(8)]
_INNER_Y = [(int(round(_BY + r * _SQ + 0.2 * _SQ)), int(round(_BY + r * _SQ + 0.8 * _SQ))) for r in range(8)]
_G_LO = np.array(L.GREEN_HSV[0], dtype=np.uint8)
_G_HI = np.array(L.GREEN_HSV[1], dtype=np.uint8)


def occupancy(frame) -> list[list[bool]]:
    occ = []
    for (y0, y1) in _INNER_Y:
        row = []
        for (x0, x1) in _INNER:
            row.append(float(frame[y0:y1, x0:x1].std()) > L.OCC_STD_THRESHOLD)
        occ.append(row)
    return occ


def clock_lit(frame) -> bool:
    return (float(crop(frame, L.TOP_CLOCK).mean()) > L.LIT_MEAN_THRESHOLD
            or float(crop(frame, L.BOTTOM_CLOCK).mean()) > L.LIT_MEAN_THRESHOLD)


def green_fraction(board) -> float:
    hsv = cv2.cvtColor(board, cv2.COLOR_BGR2HSV)
    # S > 90, V > 120 are strict lower bounds
    mask = cv2.inRange(hsv, _G_LO + np.array([0, 1, 1], np.uint8), _G_HI)
    return float(np.count_nonzero(mask)) / mask.size


def board_small(board):
    g = cv2.cvtColor(board, cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, (L.MOVE_DOWNSCALE, L.MOVE_DOWNSCALE), interpolation=cv2.INTER_AREA)


# ------------------------------------------------------------------ media helpers
def ffprobe_json(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                          str(path)], capture_output=True, text=True)
    if out.returncode != 0:
        fail("ffprobe failed", stderr=out.stderr[-2000:])
    return json.loads(out.stdout)


def frame_at(path, t):
    """Accurately decoded BGR frame at time t (seconds), via ffmpeg."""
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(path), "-frames:v", "1",
           "-f", "image2pipe", "-vcodec", "png", "-"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode != 0 or not out.stdout:
        return None
    return cv2.imdecode(np.frombuffer(out.stdout, np.uint8), cv2.IMREAD_COLOR)


def run_vad(path, mic_stream, tmpdir):
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    wav = Path(tmpdir) / "mic16k.wav"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-map", f"0:a:{mic_stream}", "-ac", "1",
           "-ar", "16000", "-f", "wav", str(wav)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        fail("ffmpeg mic extraction failed", stderr="\n".join(r.stderr.splitlines()[-30:]))
    audio = decode_audio(str(wav), sampling_rate=16000)
    silent_frac = float(np.mean(np.abs(audio) < 1e-4)) if len(audio) else 1.0
    opts = VadOptions(min_silence_duration_ms=L.VAD_MIN_SILENCE_MS,
                      speech_pad_ms=L.VAD_SPEECH_PAD_MS)
    ts = get_speech_timestamps(audio, opts)
    regions = [[round(c["start"] / 16000.0, 3), round(c["end"] / 16000.0, 3)] for c in ts]
    return regions, silent_frac


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--out", default=os.path.join(os.environ.get("SHORTS_TMP", "/tmp/claude-shorts"), "longform"))
    ap.add_argument("--mic-stream", type=int, default=None,
                    help="audio stream index for VAD (default 1, or 0 if only one stream)")
    ap.add_argument("--no-vad", action="store_true", help="skip VAD (debugging only)")
    ap.add_argument("--dump-samples", action="store_true", help="also write samples.json (debug)")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    if not src.is_file():
        fail(f"input not found: {src}")
    out = Path(args.out)
    review = out / "review"
    review.mkdir(parents=True, exist_ok=True)

    probe = ffprobe_json(src)
    vstreams = [s for s in probe["streams"] if s["codec_type"] == "video"]
    astreams = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    if not vstreams:
        fail("no video stream")
    v = vstreams[0]
    if (int(v["width"]), int(v["height"])) != (L.SRC_W, L.SRC_H):
        fail(f"expected {L.SRC_W}x{L.SRC_H} source, got {v['width']}x{v['height']}")
    duration = float(probe["format"]["duration"])
    num, den = (int(x) for x in v.get("avg_frame_rate", "60/1").split("/"))
    fps = num / (den or 1)
    warnings = []
    if not astreams:
        fail("no audio stream")
    mic = args.mic_stream
    if mic is None:
        mic = 1 if len(astreams) > 1 else 0
    if mic >= len(astreams):
        fail(f"--mic-stream {mic} out of range ({len(astreams)} audio streams)")

    # -------------------------------------------------- sequential visual pass
    step = max(1, round(fps / L.SAMPLE_HZ))
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        fail("OpenCV could not open the input")
    samples, diff_times, thumbs = [], [], []
    prev_small = None
    next_thumb = 0.0
    idx = 0
    t0 = time.time()
    last_log = t0
    while True:
        if idx % step:
            if not cap.grab():
                break
            idx += 1
            continue
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        idx += 1
        board = crop(frame, L.BOARD)
        occ = occupancy(frame)
        small = board_small(board)
        if prev_small is not None:
            frac = float(np.count_nonzero(cv2.absdiff(small, prev_small) > L.MOVE_DIFF_PIXEL)) / small.size
            if frac > L.MOVE_DIFF_FRACTION:
                diff_times.append(t)
        prev_small = small
        samples.append({"t": round(t, 3), "init": L.is_starting_occupancy(occ), "lit": clock_lit(frame),
                        "green": round(green_fraction(board), 5)})
        if t >= next_thumb:
            g = crop(frame, L.GAME_CROP)
            th = cv2.resize(g, (270, round(270 * g.shape[0] / g.shape[1])), interpolation=cv2.INTER_AREA)
            thumbs.append((t, th))
            next_thumb += 8.0
        if time.time() - last_log > 10:
            last_log = time.time()
            log(action="detect", stage="frames", t=round(t, 1), duration=round(duration, 1),
                elapsed=round(last_log - t0, 1))
    cap.release()
    log(action="detect", stage="frames", status="complete", samples=len(samples),
        elapsed=round(time.time() - t0, 1))

    moves = L.merge_events(diff_times)
    detected = L.detect_games(samples)

    # -------------------------------------------------- VAD
    speech, silent_frac = [], None
    if not args.no_vad:
        with tempfile.TemporaryDirectory() as td:
            speech, silent_frac = run_vad(src, mic, td)
        if silent_frac > 0.95:
            warnings.append(f"mic stream {mic} is digital silence {silent_frac:.0%} of the time; "
                            f"check the OBS track order and pass --mic-stream N")
        log(action="detect", stage="vad", regions=len(speech))

    # -------------------------------------------------- review crops + games.json
    games = []
    for n, d in enumerate(detected, start=1):
        start, popup = d["start"], d["popup"]
        later = [x["start"] for x in detected if x["start"] > start]
        until = popup if popup is not None else (min(later) if later else duration)
        n_moves = sum(1 for m in moves if start <= m < until)
        start_png = review / f"game_{n}_start.png"
        f_top, f_bot = frame_at(src, start + 0.1), frame_at(src, start + 2.0)
        if f_top is not None and f_bot is not None:
            cv2.imwrite(str(start_png), np.vstack([crop(f_top, L.TOP_BAR), crop(f_bot, L.BOTTOM_BAR)]))
        end_rel = None
        if popup is not None:
            t_end = popup + L.POPUP_REVIEW_DELAY
            if later:
                t_end = min(t_end, min(later) - 0.2)
            f_end = frame_at(src, t_end)
            if f_end is not None:
                end_png = review / f"game_{n}_end.png"
                cv2.imwrite(str(end_png), crop(f_end, L.POPUP_CROP))
                end_rel = f"review/{end_png.name}"
        games.append({
            "n": n, "start": round(start, 2), "popup": None if popup is None else round(popup, 2),
            "move_events": n_moves,
            "review_start_png": f"review/{start_png.name}", "review_end_png": end_rel,
            "time_control": None, "elo_before": None, "result": None, "result_detail": None,
            "elo_after": None, "aborted": None,
        })
        if n_moves < L.MIN_MOVES_FOR_REAL_GAME:
            warnings.append(f"game {n} has only {n_moves} move events; treated as aborted unless "
                            f"Claude sets aborted=false")

    # contact sheet
    if thumbs:
        cols = 8
        h = thumbs[0][1].shape[0]
        rows = (len(thumbs) + cols - 1) // cols
        sheet = np.zeros((rows * h, cols * 270, 3), np.uint8)
        for i, (t, th) in enumerate(thumbs):
            r, c = divmod(i, cols)
            tile = th.copy()
            label = L.fmt_ts(t)
            cv2.rectangle(tile, (0, 0), (110, 34), (0, 0, 0), -1)
            cv2.putText(tile, label, (6, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
            sheet[r * h:(r + 1) * h, c * 270:(c + 1) * 270] = tile[:h]
        cv2.imwrite(str(review / "contact.png"), sheet)

    games_doc = {
        "input": str(src), "duration": round(duration, 3),
        "date_prefix": L.date_prefix_from_name(src.name), "mic_stream": mic, "games": games,
    }
    (out / "games.json").write_text(json.dumps(games_doc, indent=2))
    (out / "events.json").write_text(json.dumps({"moves": moves, "speech": speech}))
    if args.dump_samples:
        (out / "samples.json").write_text(json.dumps(samples))

    # longest in-game move gap, for reporting
    gaps = []
    for g in games:
        end = g["popup"] if g["popup"] is not None else duration
        pts = [g["start"]] + [m for m in moves if g["start"] <= m <= end] + [end]
        gaps.append(round(max((b - a for a, b in zip(pts, pts[1:])), default=0.0), 2))

    print(json.dumps({
        "action": "longform_detect", "games_json": str(out / "games.json"),
        "events_json": str(out / "events.json"), "review_dir": str(review),
        "games": [{"n": g["n"], "start": g["start"], "popup": g["popup"], "move_events": g["move_events"],
                   "longest_move_gap": gap} for g, gap in zip(games, gaps)],
        "move_events": len(moves), "speech_regions": len(speech), "mic_stream": mic,
        "audio_streams": len(astreams), "fps": fps, "duration": round(duration, 3),
        "elapsed_sec": round(time.time() - t0, 1), "warnings": warnings,
    }, indent=2))


if __name__ == "__main__":
    main()
