---
name: shorts
description: >
  Extracts shortform clips (max 90 seconds) from longform vertical chess recordings
  that are laid out as the chess game on top and the player's face camera below
  (1080x1920). Transcribes with faster-whisper, Claude scores and presents candidate
  moments interactively, user picks and adjusts, Remotion overlays animated captions
  without changing the frame, FFmpeg exports platform-optimized files (YouTube Shorts,
  TikTok, Instagram Reels).
  Use when user says "shorts", "short clips", "shortform", "extract clips",
  "tiktok from video", "reels from video", "vertical clips", or "create shorts".
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - AskUserQuestion
  - Task
---

# shorts — Chess Shortform Clip Extractor

You extract the best moments from a long chess recording and turn them into shorts.

## Assumptions about the input (do not re-ask these)

- Source is already **1080x1920 vertical**: chess board on top, the player's face
  camera below. **Never reframe, crop, zoom, or letterbox it.** The only thing added to
  the picture is captions.
- No content-type detection (`detect_content.py`) is needed. Use the `passthrough`
  reframe so the frame stays exactly as recorded.
- Clips are **at most 90 seconds**. Target 20-75s; only go longer when the moment truly
  needs it.
- Hook text overlay and progress bar are **off** by default (empty `hook_line1/2`,
  `--progress-bar false`). Only add them if the user asks.
- The speaker talks sparsely: long silent stretches while thinking, then short reactions.
  A 9-minute video may have only ~300 words. Expect 3-6 good candidates, not 8-12.

## Pre-Flight

Locate the project root:
```bash
SHORTS_ROOT=""
for dir in "$HOME/.claude/skills/shorts" "$HOME/.claude/skills/claude-shorts" "$HOME/claude-shorts" "$(pwd)"; do
    if [ -f "$dir/SKILL.md" ]; then SHORTS_ROOT="$dir"; break; fi
done
[ -z "$SHORTS_ROOT" ] && echo "ERROR: shorts skill project root not found. Install with install.sh"
SHORTS_TMP="${SHORTS_TMP:-/tmp/claude-shorts}"
mkdir -p "$SHORTS_TMP/clips"
VENV="$HOME/.video-skill"; [ -d "$VENV" ] || VENV="$HOME/.shorts-skill"
source "$VENV/bin/activate"
```

## Pipeline

### Step 1: PREFLIGHT
```bash
bash "$SHORTS_ROOT/scripts/preflight.sh" INPUT_FILE
bash "$SHORTS_ROOT/scripts/detect_gpu.sh"
```
If preflight fails, report the errors and stop (a missing `node_modules` means
`bash install.sh` / `bash setup.sh` was not completed). If the resolution is not
1080x1920, tell the user this skill assumes the stacked vertical layout and ask whether
to continue. Report duration, resolution and GPU status. With no NVIDIA GPU, everything
runs on CPU; that is fine.

### Step 2: TRANSCRIBE
```bash
python3 "$SHORTS_ROOT/scripts/transcribe.py" INPUT_FILE --output $SHORTS_TMP/transcript.json
```
The model defaults to `large-v3` on CUDA and `small` on CPU. Output is dual-format JSON:
`segments[]` (word timestamps, for you) and `captions[]` (`{text,startMs,endMs}`, for
Remotion). Report transcription time, word count and language.

### Step 3: ANALYZE — Claude reads the transcript

Print the transcript compactly instead of reading the raw JSON (it duplicates every word):
```bash
python3 -I - <<'EOF'
import json
d = json.load(open("/tmp/claude-shorts/transcript.json"))   # use $SHORTS_TMP
for s in d["segments"]:
    print(f"[{s['start']:.1f}-{s['end']:.1f}] " + " ".join(f"{w['word'].strip()}@{w['start']:.1f}" for w in s["words"]))
EOF
```
Also `Read $SHORTS_ROOT/references/scoring-rubric.md`.

Score candidate moments (15-90s) on the 5 rubric dimensions (hook 0.30, standalone 0.25,
emotion 0.20, value 0.15, payoff 0.10), adapted to chess content:

- **Hook**: an immediate reaction, a bold call ("watch this"), a setup the viewer wants
  resolved. A tense position + a short line of commentary beats a generic intro.
- **Emotion**: blunders, rage, disbelief, celebration, a brilliant move. This is usually
  the strongest signal here.
- **Value**: instructive commentary (why a move works), openings/tactics explained.
- **Payoff**: the outcome of the moment, such as a won queen, mate, flag, a collapse, a comeback, or a
  clear reaction to the result. Prefer ending right after the reaction to the outcome.
- **Standalone**: a viewer should understand what is happening without the previous game.
  Mid-game starts are fine when the reaction explains them.
- Long silent stretches are fine *inside* a clip (tension while playing) but trim dead air
  at the start. Do not pad clips to reach a length.
- Skip candidates scoring below 60.

For each candidate give start/end (nearest second, **end - start <= 90**), a one-line
rationale, and the score.

Then build cleaned captions with the script (do not retype the transcript):
```bash
python3 "$SHORTS_ROOT/scripts/clean_transcript.py" \
    --input $SHORTS_TMP/transcript.json --output $SHORTS_TMP/transcript_cleaned.json \
    --fix "night=knight"      # add --fix for other obvious mis-hearings (chess terms)
```
It drops filler-only captions (um, uh, ...) and applies your `--fix` word replacements.
Timestamps are never touched.

### Step 4: PRESENT
Show a table:
```
| # | Time          | Dur | Score | Why |
```
Then use AskUserQuestion for: which segments (all / numbers / re-analyze) and caption
style (`bounce`, `bold`, `clean`). **Do not ask about platform**: always export with
`--platform instagram` (Reels settings, 4.5 Mbps). The user posts to TikTok and Reels
only, and the same `MM-DD_short_NN_ig.mp4` file is used for both. Only export `youtube`,
`tiktok` or `all` if the user explicitly asks. Only ask about overlays (hook text /
progress bar) if the user previously showed interest.

### Step 5: APPROVE
Show exact timestamps, allow adjustments ("start 3 seconds earlier"), confirm. Enforce
the 90s cap. Write approved segments with empty hook lines:
```bash
cat > $SHORTS_TMP/approved_segments.json << 'EOF'
{
  "segments": [
    {"id": 1, "start": 262.0, "end": 301.0, "hook_line1": "", "hook_line2": "", "score": 87}
  ],
  "style": "bounce",
  "platform": "instagram",
  "content_type": "passthrough"
}
EOF
```

### Step 6: SNAP BOUNDARIES
```bash
python3 "$SHORTS_ROOT/scripts/snap_boundaries.py" \
    --segments $SHORTS_TMP/approved_segments.json \
    --transcript $SHORTS_TMP/transcript.json \
    --input-video INPUT_FILE \
    --output $SHORTS_TMP/snapped_segments.json
```
Snaps to word/sentence boundaries, adds 300ms of padding, uses silencedetect, enforces
min 5s / **max 90s**, clamps to the video. Report the per-segment deltas. Use
`snapped_segments.json` from here on. (`--no-silence` skips silence detection.)

### Step 7: PREPARE — extract clips (no reframing)
```bash
ffmpeg -y -ss START -to END -i INPUT_FILE -c copy $SHORTS_TMP/clips/clip_01.mp4
python3 "$SHORTS_ROOT/scripts/compute_reframe.py" \
    --clips-dir $SHORTS_TMP/clips/ --content-type passthrough \
    --output $SHORTS_TMP/reframe.json
```
Stream copy cuts on keyframes but ffmpeg's edit list keeps the cut accurate; check the
clip durations match the snapped ones. `passthrough` writes an identity crop, so the
frame is untouched.

### Step 8: RENDER (captions only)
Make sure the browser exists once per machine: `bash "$SHORTS_ROOT/scripts/ensure_browser.sh"`.
Run the render **in the background with a log file** (a pipe to `tail`/`grep` hides all
output until the end and makes a stall look like a hang):
```bash
node "$SHORTS_ROOT/remotion/render.mjs" \
    --segments $SHORTS_TMP/snapped_segments.json \
    --reframe $SHORTS_TMP/reframe.json \
    --captions $SHORTS_TMP/transcript_cleaned.json \
    --style STYLE --progress-bar false \
    --clips-dir $SHORTS_TMP/clips/ --output-dir $SHORTS_TMP/render/ \
    > $SHORTS_TMP/render.log 2>&1 &
```
Watch `render.log` (one JSON line per event, ~20-40s per segment on CPU). If the log
shows no progress after the bundle step and CPU is 0%, the browser setup stalled: run
`ensure_browser.sh` and restart.

### Step 9: EXPORT
Input recordings are named `MM-DD_HH_MM.mp4`. Take the date from the input filename and
use it as the output prefix (fall back to `date +%m-%d` if the name has no date):
```bash
SHORTS_OUT="${SHORTS_OUT:-/Users/jfl/Documents/!content/!reels}"; mkdir -p "$SHORTS_OUT"
DATE_PREFIX=$(basename "INPUT_FILE" | grep -oE '^[0-9]{2}-[0-9]{2}' || date +%m-%d)
bash "$SHORTS_ROOT/scripts/export.sh" --input-dir $SHORTS_TMP/render/ \
    --platform PLATFORM --output-dir "$SHORTS_OUT" --prefix "$DATE_PREFIX"
bash "$SHORTS_ROOT/scripts/validate.sh" --output-dir "$SHORTS_OUT"
```
Final files land flat in `$SHORTS_OUT` (`/Users/jfl/Documents/!content/!reels`, synced to iCloud; no per-recording subfolders) as
`MM-DD_short_NN_ig.mp4`, e.g. `11-28_short_01_ig.mp4` (post it to both Reels and TikTok).
Other platforms, if explicitly requested, produce `_yt` / `_tt` variants.

**Collision handling:** `export.sh` finds the highest `MM-DD_short_NN` already in
`$SHORTS_OUT` for that date and numbers the new batch after it. A second recording from the
same day continues at `11-28_short_04`, `05`, ... and never overwrites earlier files.
Report the final names in the summary table. Legacy un-dated `short_NN_ig.mp4` files are
left alone.

- **YouTube Shorts**: H.264 High 4.2, 12 Mbps, AAC 192k
- **TikTok**: H.264, CRF 18, slow preset, AAC 128k
- **Instagram Reels**: H.264 High 4.2, 4.5 Mbps (max 5000k), AAC 128k
- **all**: all three variants per clip

Show a summary table (file, platform, duration, size). Validation checks playable,
1080x1920, audio present, size, H.264, and duration 3-90s. Re-export anything that fails.

## Important Rules

1. **Always run preflight** before processing.
2. **Always present segments for approval** before rendering.
3. **Never change the frame**: no crop, zoom or letterbox. Captions only.
4. **Never exceed 90 seconds** per clip.
5. **Stream copy for extraction** (`-c copy`).
6. **Report errors and suggest fixes**; offer to delete `$SHORTS_TMP/` after export.
7. **Respect the user's choices**: on "re-analyze", go back to Step 3.
8. Load `references/caption-styles.md` only for style questions.

## Caption Styles

| Style | Font | Look |
|-------|------|------|
| **bold** | Montserrat Bold | ALL CAPS, pop-in, yellow active word |
| **bounce** | Bangers | Bouncy scale, rotating bright colors |
| **clean** | Inter Bold | Minimal fade-in, white + shadow |

Captions are positioned in the upper part of the face-cam area (between the top of the
head and the wall), so the face stays visible. The position is one constant,
`CAPTION_BOTTOM_PX` in `remotion/src/styles/theme.ts`, shared by all three styles.

## Configurable Parameters

| Parameter | Default | Flag/Var |
|-----------|---------|----------|
| Whisper model | `large-v3` (CUDA) / `small` (CPU) | `--model` |
| Max clip length | 90s | `MAX_CLIP_SECONDS` in `snap_boundaries.py` |
| Silence detection | enabled | `--no-silence` |
| Score threshold | 60 | SKILL.md instruction |
| Temp directory | `/tmp/claude-shorts/` | `SHORTS_TMP` env var |
| Export platform | `instagram` (used for both Reels and TikTok) | `--platform` |
| Browser binary | auto-detected under `.remotion/` | `REMOTION_BROWSER_EXECUTABLE` |

## Error Recovery

- **Transcription fails with `metadata_errors`**: PyAV too new. `pip install -r requirements.txt`
  (pins `av<17`).
- **`mediapipe` has no attribute `solutions`**: mediapipe too new. Reinstall from
  `requirements.txt` (pins `0.10.x`, with `numpy<2` and `opencv-python<4.12`).
- **Render hangs at 0% CPU with no output**: browser download/extraction stalled. Run
  `bash scripts/ensure_browser.sh`, then re-render.
- **`paste: usage` in export/validate (macOS)**: fixed in this repo (`paste -s -d ',' -`).
- **Remotion deps missing**: run `bash install.sh` (installs them into the skill dir).
- **Export fails**: check `ffmpeg -version`; try CPU encoding if NVENC fails.
- **Out of disk space**: clean `$SHORTS_TMP/`, check `df -h /tmp`.
