#!/usr/bin/env python3
"""Composite and encode the long-form YouTube video (long-form mode, step 5).

Usage:
    python3 longform_compose.py --timeline timeline.json --assets ASSETS_DIR --input INPUT \
        [--work $SHORTS_TMP/longform/compose] [--encoder x264|videotoolbox] [--keep] [--force]

Builds rounded-corner masks, encodes every piece to a common intermediate format
(1920x1080, 60 fps, yuv420p, x264 crf 14, AAC 48 kHz stereo), concatenates them with the
concat demuxer, does the final YouTube encode (1080p60 H.264 High ~12 Mbps, AAC 384k,
loudness -14 LUFS), validates with ffprobe and writes the description .txt.
Prints one JSON report on stdout; progress lines go to stderr. Exits non-zero on failure.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import longform_lib as L  # noqa: E402

DUR_TOLERANCE = 1.5


def log(**kw):
    print(json.dumps(kw), file=sys.stderr, flush=True)


def fail(msg, **extra):
    print(json.dumps({"error": msg, **extra}, indent=2))
    sys.exit(1)


def run_ffmpeg(cmd: list[str], what: str):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"ffmpeg failed: {what}", returncode=r.returncode,
             stderr="\n".join(r.stderr.splitlines()[-30:]))


def rounded_mask(w: int, h: int, r: int, path: Path):
    """Anti-aliased rounded rectangle: draw at 4x, downscale with INTER_AREA."""
    s = 4
    big = np.zeros((h * s, w * s), np.uint8)
    R = r * s
    cv2.rectangle(big, (R, 0), (w * s - 1 - R, h * s - 1), 255, -1)
    cv2.rectangle(big, (0, R), (w * s - 1, h * s - 1 - R), 255, -1)
    for cx, cy in ((R, R), (w * s - 1 - R, R), (R, h * s - 1 - R), (w * s - 1 - R, h * s - 1 - R)):
        cv2.circle(big, (cx, cy), R, 255, -1, lineType=cv2.LINE_AA)
    small = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(path), small)


INTERMEDIATE_V = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-g", "120", "-r", "60",
                  "-pix_fmt", "yuv420p"]
INTERMEDIATE_A = ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2"]


def encode_game_piece(src, a, b, bg, mask_g, mask_c, out):
    gx, gy, gw, gh = L.GAME_CROP
    cx, cy, cw, ch = L.CAM_CROP
    wx, wy, ww, wh = L.GAME_WIN
    kx, ky, kw, kh = L.CAM_WIN
    dur = b - a
    fc = (
        f"[0:v]split=2[a][b];"
        f"[a]crop={gw}:{gh}:{gx}:{gy},scale={ww}:{wh}:flags=lanczos,format=rgba[g0];"
        f"[2:v]format=gray[mg];[g0][mg]alphamerge[g];"
        f"[b]crop={cw}:{ch}:{cx}:{cy},scale={kw}:{kh}:flags=lanczos,format=rgba[c0];"
        f"[3:v]format=gray[mc];[c0][mc]alphamerge[c];"
        f"[1:v]format=rgba[bg];[bg][g]overlay={wx}:{wy}[t];"
        f"[t][c]overlay={kx}:{ky}:shortest=1,fps=60,format=yuv420p[v];"
        f"[0:a:0]aresample=48000,apad[aout]"
    )
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
           "-loop", "1", "-framerate", "60", "-i", str(bg), "-i", str(mask_g), "-i", str(mask_c),
           "-filter_complex", fc, "-map", "[v]", "-map", "[aout]",
           *INTERMEDIATE_V, *INTERMEDIATE_A, "-t", f"{dur:.3f}", str(out)]
    run_ffmpeg(cmd, f"game piece {out.name}")


def encode_card_piece(mp4, dur, out):
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(mp4),
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-map", "0:v:0", "-map", "1:a:0", "-vf", "scale=1920:1080,fps=60,format=yuv420p",
           *INTERMEDIATE_V, *INTERMEDIATE_A, "-t", f"{dur:.3f}", "-shortest", str(out)]
    run_ffmpeg(cmd, f"card piece {out.name}")


LOUDNORM = "loudnorm=I=-14:TP=-1:LRA=11"


def measure_loudnorm(inter) -> dict | None:
    """First loudnorm pass: measure the intermediate's loudness (audio only, fast)."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(inter), "-vn", "-af",
                        LOUDNORM + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    try:
        return json.loads(txt[txt.rindex("{"):txt.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return None


def loudnorm_filter(m: dict | None) -> str:
    """Second pass with the measured values. Single-pass dynamic loudnorm lands ~2.5 LU
    short of -14 on these recordings (wide loudness range), two-pass gets within ~1 LU."""
    if not m:
        return LOUDNORM
    return (f"{LOUDNORM}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']}:linear=true")


def measure_integrated(path) -> float | None:
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    for line in tail.splitlines():
        line = line.strip()
        if line.startswith("I:"):
            try:
                return float(line.split()[1])
            except (IndexError, ValueError):
                return None
    return None


def final_encode(inter, out, encoder, afilter=LOUDNORM):
    if encoder == "videotoolbox":
        vopts = ["-c:v", "h264_videotoolbox", "-b:v", "12M", "-maxrate", "16M", "-profile:v", "high",
                 "-g", "120", "-pix_fmt", "yuv420p", "-r", "60"]
    else:
        vopts = ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-level", "4.2",
                 "-b:v", "12M", "-maxrate", "16M", "-bufsize", "24M", "-g", "120", "-bf", "2",
                 "-pix_fmt", "yuv420p", "-r", "60"]
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(inter), *vopts,
           "-af", afilter, "-c:a", "aac", "-b:a", "384k", "-ar", "48000",
           "-ac", "2", "-movflags", "+faststart", str(out)]
    run_ffmpeg(cmd, f"final encode ({encoder})")


def validate(path: Path, expected: float) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                        str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "problems": ["ffprobe failed: " + r.stderr[-500:]]}
    info = json.loads(r.stdout)
    vs = [s for s in info["streams"] if s["codec_type"] == "video"]
    aus = [s for s in info["streams"] if s["codec_type"] == "audio"]
    problems = []
    v = vs[0] if vs else {}
    if len(vs) != 1:
        problems.append(f"expected 1 video stream, got {len(vs)}")
    if (v.get("width"), v.get("height")) != (1920, 1080):
        problems.append(f"resolution {v.get('width')}x{v.get('height')} != 1920x1080")
    if v.get("r_frame_rate") != "60/1":
        problems.append(f"frame rate {v.get('r_frame_rate')} != 60/1")
    if v.get("codec_name") != "h264":
        problems.append(f"video codec {v.get('codec_name')} != h264")
    if len(aus) != 1 or aus[0].get("codec_name") != "aac":
        problems.append(f"expected one AAC audio stream, got {[a.get('codec_name') for a in aus]}")
    dur = float(info["format"].get("duration", 0))
    if abs(dur - expected) > DUR_TOLERANCE:
        problems.append(f"duration {dur:.2f}s not within ±{DUR_TOLERANCE}s of {expected:.2f}s")
    return {
        "ok": not problems, "problems": problems, "duration": round(dur, 3),
        "expected_duration": expected, "width": v.get("width"), "height": v.get("height"),
        "fps": v.get("r_frame_rate"), "video_codec": v.get("codec_name"), "profile": v.get("profile"),
        "bit_rate_mbps": round(int(info["format"].get("bit_rate", 0)) / 1e6, 2),
        "audio_streams": len(aus), "size_mb": round(path.stat().st_size / 1024 / 1024, 1),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--assets", required=True, help="dir with bg_game_N.png, title_N.mp4, outro.mp4")
    ap.add_argument("--input", help="source recording (default: timeline's input)")
    ap.add_argument("--work", default=os.path.join(os.environ.get("SHORTS_TMP", "/tmp/claude-shorts"),
                                                   "longform", "compose"))
    ap.add_argument("--encoder", choices=["x264", "videotoolbox"], default="x264")
    ap.add_argument("--keep", action="store_true", help="keep intermediates")
    ap.add_argument("--force", action="store_true", help="overwrite an existing output file")
    args = ap.parse_args()

    tl = json.loads(Path(args.timeline).read_text())
    src = Path(args.input or tl.get("input") or "")
    if not src.is_file():
        fail(f"input not found: {src}")
    assets = Path(args.assets)
    out_mp4, out_txt = Path(tl["output_mp4"]), Path(tl["output_txt"])
    if out_mp4.exists() and not args.force:
        fail(f"output exists: {out_mp4} (re-run longform_plan.py for a new number, or --force)")
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    mask_g, mask_c = work / "mask_game.png", work / "mask_cam.png"
    rounded_mask(L.GAME_WIN[2], L.GAME_WIN[3], L.GAME_RADIUS, mask_g)
    rounded_mask(L.CAM_WIN[2], L.CAM_WIN[3], L.CAM_RADIUS, mask_c)

    pieces = tl["pieces"]
    files = []
    for i, p in enumerate(pieces):
        out = work / f"piece_{i:03d}.mp4"
        log(action="compose", stage="piece", index=i + 1, total=len(pieces), kind=p["kind"],
            elapsed=round(time.time() - t0, 1))
        if p["kind"] == "game":
            bg = assets / f"bg_game_{p['game_index']}.png"
            if not bg.is_file():
                fail(f"missing background {bg}")
            encode_game_piece(src, float(p["src_start"]), float(p["src_end"]), bg, mask_g, mask_c, out)
        else:
            mp4 = assets / (f"title_{p['game_index']}.mp4" if p["kind"] == "title" else "outro.mp4")
            if not mp4.is_file():
                fail(f"missing asset {mp4}")
            encode_card_piece(mp4, float(p["duration"]), out)
        files.append(out)

    lst = work / "list.txt"
    lst.write_text("".join(f"file '{f.as_posix()}'\n" for f in files))
    inter = work / "long_intermediate.mp4"
    log(action="compose", stage="concat", elapsed=round(time.time() - t0, 1))
    run_ffmpeg(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                "-c", "copy", str(inter)], "concat")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    expected = float(tl["expected_duration"])
    encoder = args.encoder
    log(action="compose", stage="loudness_measure", elapsed=round(time.time() - t0, 1))
    afilter = loudnorm_filter(measure_loudnorm(inter))
    log(action="compose", stage="final_encode", encoder=encoder, elapsed=round(time.time() - t0, 1))
    final_encode(inter, out_mp4, encoder, afilter)
    report = validate(out_mp4, expected)
    fallback = None
    if not report["ok"] and encoder == "videotoolbox":
        fallback = {"from": "videotoolbox", "problems": report["problems"]}
        encoder = "x264"
        log(action="compose", stage="final_encode", encoder=encoder, fallback=True)
        final_encode(inter, out_mp4, encoder, afilter)
        report = validate(out_mp4, expected)
    lufs = measure_integrated(out_mp4)
    report["loudness_lufs"] = lufs
    if lufs is not None and abs(lufs + 14) > 1.5:
        report.setdefault("warnings", []).append(f"integrated loudness {lufs} LUFS (target -14)")

    out_txt.write_text(tl["description"] + "\n", encoding="utf-8")
    if report["ok"] and not args.keep:
        shutil.rmtree(work, ignore_errors=True)

    result = {
        "action": "longform_compose", "ok": report["ok"], "output_mp4": str(out_mp4),
        "output_txt": str(out_txt), "encoder": encoder, "fallback": fallback,
        "series_type": tl["series_type"], "episode": tl["episode"],
        "duration_hms": L.fmt_ts(report.get("duration") or 0),
        "chapters": [f"{L.fmt_ts(c['t'])} {c['label']}" for c in tl.get("chapters", [])],
        "validation": report, "work_dir": str(work), "kept_intermediates": args.keep or not report["ok"],
        "elapsed_sec": round(time.time() - t0, 1),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
