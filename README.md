# claude-shorts

![claude-shorts header](claude-shorts-header.jpeg)

Interactive longform-to-shortform video creator powered by [Claude Code](https://docs.anthropic.com/en/docs/claude-code). Extracts viral-ready vertical clips from long videos using Claude as the intelligent orchestrator with Remotion-rendered premium animated captions.

## How It Works

Claude Code guides you through a 10-step interactive pipeline:

1. **Preflight** - Validates input video, checks disk space, detects GPU
2. **Transcribe** - GPU-accelerated transcription with word-level timestamps (faster-whisper)
3. **Detect Content** - Auto-classifies: talking-head, screen recording, or podcast
4. **Analyze** - Claude reads the full transcript and scores 8-12 candidate segments
5. **Present** - Shows candidates in a formatted table with scores, hooks, and rationale
6. **Approve** - You pick segments, adjust timecodes, choose caption style and platform
7. **Snap Boundaries** - Aligns cut points to word boundaries, sentence endings, and audio silences
8. **Prepare** - Extracts clips (FFmpeg stream copy) and computes reframe coordinates
9. **Render** - Remotion renders 1080x1920 vertical video with animated captions
10. **Export** - Platform-optimized encoding (YouTube Shorts, TikTok, Instagram Reels)

## Demo

> Demo video/GIF coming soon — showing the full pipeline from input to rendered short with Bold-style captions.

## Features

- **Claude-powered segment scoring** - 5-dimension rubric (hook strength, coherence, emotion, value density, payoff) with weighted scoring. No heuristic keyword matching - Claude understands narrative arcs.
- **3 caption styles** - Bold (ALL CAPS, yellow highlights), Bounce (bouncy spring, rotating colors), Clean (minimal fade-in)
- **Cursor tracking** - For screen recordings, detects mouse cursor via frame differencing and smoothly pans the crop to follow it
- **Audio-aware boundary snapping** - Never cuts mid-word or mid-sentence. Extends to natural sentence endings and silence points.
- **Remotion rendering** - React-based single-pass rendering with spring animations, word-level karaoke highlighting, hook text overlays, and progress bars
- **GPU acceleration** - CUDA for transcription, NVENC for export encoding (falls back to CPU gracefully)

## Prerequisites

- **FFmpeg** (system package)
- **Python 3.10+**
- **Node.js 18+**
- **Claude Code** (CLI)
- **NVIDIA GPU** recommended (for CUDA transcription + NVENC encoding)

## Installation

```bash
# Clone the repository
git clone https://github.com/AgriciDaniel/claude-shorts.git
cd claude-shorts

# Install Python + Node.js dependencies
bash setup.sh

# Install as a Claude Code skill
bash install.sh
```

### Windows

claude-shorts requires Unix tools (FFmpeg, bash). On Windows, use [WSL 2](https://learn.microsoft.com/en-us/windows/wsl/install):

```bash
# Inside WSL
git clone https://github.com/AgriciDaniel/claude-shorts.git
cd claude-shorts
bash setup.sh
bash install.sh
```

### What `setup.sh` does

- Creates a Python virtual environment at `~/.shorts-skill/` (or reuses `~/.video-skill/` if it exists)
- Installs `faster-whisper`, `mediapipe`, `numpy`, `opencv-python`, and PyTorch (CUDA or CPU variant)
- Runs `npm install` in the `remotion/` directory
- Checks for system dependencies (FFmpeg, jq)

## Usage

In Claude Code, invoke the skill:

```
/shorts
```

Then provide your video file when prompted. Claude will:

1. Transcribe the video
2. Present scored segment candidates
3. Ask which segments to render, caption style, and target platform
4. Render and export the final shorts

### Example Interaction

```
You: /shorts ~/Videos/my-talk.mp4
Claude: [Transcribes, detects content type, scores segments]

| # | Time          | Dur  | Score | Hook                           |
|---|---------------|------|-------|--------------------------------|
| 1 | 04:22 - 05:01 | 39s  | 87    | "Nobody talks about this..."  |
| 2 | 12:45 - 13:28 | 43s  | 82    | "Here's the exact framework." |
| 3 | 08:11 - 08:52 | 41s  | 79    | "I tested this for 6 months." |

Claude: Which segments? Caption style? Platform?
You: 1 and 3, bounce style, youtube

Claude: [Snaps boundaries, extracts clips, renders, exports]
Output: shorts/short_01_yt.mp4, shorts/short_03_yt.mp4
```

## Long-form mode (YouTube) — "Road to 2000"

Only when you explicitly ask for a YouTube / long-form video (e.g. `/shorts make shorts
and a YouTube video from ~/Recordings/.../11-28_14_59.mp4`), the skill also turns the whole
vertical chess session into a 1920x1080 60 fps episode. A plain shorts request never runs
any of this.

```
INPUT 11-28_14_59.mp4 (1080x1920, 60 fps, OBS tracks: mix / mic / game)
  1. scripts/longform_detect.py   → games.json, events.json, review/*.png
  2. Claude reads review PNGs     → fills Elo, time control, result, aborted; you confirm
  3. scripts/longform_plan.py     → timeline.json (end rule, dead-air cuts, naming, chapters)
  4. remotion/render_longform.mjs → bg_game_N.png, title_N.mp4, outro.mp4
  5. scripts/longform_compose.py  → ~/Documents/!content/!long/road-to-2k/<type>/RT2K_<TYPE>_<N>.mp4 + .txt
```

- **Game detection:** a game starts at the first 10 Hz sample with the starting position
  on the board *and* a lit (white) clock (the "seeking opponent" screen shows the starting
  position with grey clocks). It ends at chess.com's result popup (the green "Game Review"
  button), accepted only ≥ 5 s after the start and when it persists for ≥ 3 samples.
- **End rule:** the game is cut 0.1 s before the popup, unless you are talking then (or
  start within 2 s); then it runs until you stop (gaps < 1.5 s chain, +0.3 s pad, max 30 s).
  Speech comes from Silero VAD on the mic track, not from Whisper.
- **Dead air:** inside a game, any stretch > 10 s with no speech and no board movement is
  cut, keeping 1 s on each side.
- **Layout:** game on the left (884x1031), the full face cam on the right (760x428) with
  the Elo meter ("ROAD TO 2000", fill = (Elo − 1000) / 1000, with the episode's type, e.g. BULLET, below the bar) above it and socials below,
  over a static "Synthwave Grid" neon background. A 3 s title card (`BULLET / ROAD TO 2000
  / GAME N / 1564 elo`) precedes each game; a 15 s outro leaves its right half empty for
  YouTube end screens.
- **Series type** comes from the starting clock (< 3:00 bullet, < 10:00 blitz, else rapid;
  majority wins if mixed). **Naming:** `RT2K_<TYPE>_<N>.mp4` (e.g. `RT2K_BULLET_1.mp4`, no date);
  N = episode = one past the highest `RT2K_<TYPE>_N.*` already in that type folder (per type;
  legacy date-named files are ignored). Shown on the title cards and outro.
- **Encoding:** 1080p60 H.264 High, 12 Mbps (16 max), AAC 384k, loudness −14 LUFS,
  `+faststart`. `--encoder videotoolbox` is available (falls back to x264 on failure).
- The `.txt` next to the video holds the title suggestion, chapters (only with ≥ 3 games,
  each ≥ 10 s) and socials.
- **Shorts** now export to `~/Documents/!content/!reels/` (`SHORTS_OUT` still overrides).

### Tests

```bash
source ~/.shorts-skill/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q tests/            # fixture tests skip if the fixture is missing
ROAD2K_FIXTURES=/path/to/fixtures python -m pytest -q tests/ -m slow
```

`tests/test_longform_lib.py` covers the pure rules (end rule, dead-air trim, classify,
naming, meter, chapters, description) with the F1 golden values;
`tests/test_longform_detect.py` runs detection on the private fixture
`bullet3_11-28_14_59.mp4` (never committed: it shows a face and a home).
`tests/fixtures_games_f1.json` holds the golden, media-free game data.

### Manual verification checklist

1. In Finder, check that `~/Documents/!content/!reels/` contains the previous shorts and
   that `!content/!long/road-to-2k/` has `bullet/`, `blitz/` and `rapid/`.
2. In Claude Code, run `/shorts make shorts and a YouTube video from
   /Users/jfl/Recordings/Chess/RoadTo2k/MIXED/11-28_14_59.mp4`.
3. Expect a boundaries table showing 3 bullet games with starts ≈ 0:04, 2:28 and 4:03,
   Elo 1564 / 1554 / 1554, and results Loss / Draw / Win.
4. Expect the output `~/Documents/!content/!long/road-to-2k/bullet/RT2K_BULLET_1.mp4`,
   about 6:39 long, and `RT2K_BULLET_1.txt` with the chapters 0:00 / 2:26 / 4:03.
5. Watch: each title card (3 s), then each game. Each game should end right before the
   result popup, except that game 2 should continue through "…All right, that's it." and
   game 3 through "That's the end of my three game set right there."
6. Check that the outro's right half is empty, then add end-screen elements in YouTube
   Studio.
7. Ask for shorts only (no YouTube mention): confirm that no long-form steps run.
8. If a game was missed or mis-cut, reply with `game N: M:SS-M:SS`.

### Implementation notes

Decisions made while building the long-form mode (from the integration plan), and where
the code deviates from the plan because the fixtures/reality said otherwise:

- **Popup review crop and timing.** The plan's popup crop `(200,300,700,600)` cut off the
  result title ("White Won"), and at popup + 1.0 s chess.com is still animating the rating
  (F1 game 1 showed `1555` on the way to `1554`). The crop is now `(200,255,700,660)` and
  is taken at popup + 2.5 s (clamped before the next game's start). Constants:
  `POPUP_CROP`, `POPUP_REVIEW_DELAY` in `scripts/longform_lib.py`.
- **Move-event count.** With the plan's rule (10 Hz board diff > 1 % of pixels, merged
  within 0.4 s) F1 gives 263 events (100 / 66 / 91 per game, longest in-game gap 5.6 s),
  not the 452 / 6.5 s quoted in the plan (probably counted before merging). Only the
  "< 10 s gaps, no cuts on F1" property matters, and it holds.
- **Detected start times** land on the 10 Hz sample grid (4.20 / 147.70 / 243.30 vs. the
  golden 4.17 / 147.72 / 243.25), well within the ±0.25 s tolerance. The E2E run uses the
  golden `tests/fixtures_games_f1.json` values, as the plan specifies.
- **Fonts are bundled, not fetched.** `@remotion/google-fonts` loads fonts from Google at
  render time, which conflicts with "no network access in any script". Orbitron and Inter
  variable TTFs (OFL, licence in `remotion/public/fonts/OFL.txt`) are loaded with the
  FontFace API inside `delayRender`. `@remotion/google-fonts` was therefore not added.
- **simple-icons** `^16` (the current major; exports `siYoutube`, `siInstagram`,
  `siTiktok`).
- **Outro title size.** At the specified 96 px the "ROAD TO 2000" line is ~880 px wide and
  crosses x = 960 into the area reserved for end screens; it is 84 px (letter-spacing
  .02em) so it stays inside x 96–900.
- **Title-card spacing.** Lines are stacked with the mockup's 8 px gap; `GAME N` has
  margin-top 18 and the Elo line margin-top 90 as specified. Letter-spaced lines get a
  matching left padding so they stay optically centred.
- **Date prefix** is also recognised inside names like `bullet3_11-28_14_59.mp4`
  (pattern `MM-DD_HH_MM` anywhere), falling back to a leading `MM-DD`, then today.
- **Popup-less games.** If the starting position reappears with a lit clock after the
  board has left the starting position (≥ 5 s after the start), the running game is
  closed with `popup = null` and a new one opens; a null-popup game ends at
  `next_start − 0.05`.
- **Aborted safeguard.** A game with < 4 move events is dropped unless Claude sets
  `aborted: false`; the reason is recorded in `timeline.json` (`dropped_games`) and in the
  warnings.
- **Overrides** are available as `longform_plan.py --override "game N: M:SS-M:SS"`
  (repeatable). An unknown game number adds a manual game.
- **Two-pass loudness.** The plan's single-pass `loudnorm=I=-14:TP=-1:LRA=11` measured
  −16.5 LUFS on F1 (the source's loudness range is wider than LRA 11, so dynamic mode
  falls short). `longform_compose.py` first measures the intermediate, then runs loudnorm
  with the measured values: F1 comes out at −14.7 LUFS, peaks −0.9 dBFS. The validation
  report includes `loudness_lufs` and warns if it is more than 1.5 LU off.
- **Bitrate.** With the specified x264 settings (`-b:v 12M -maxrate 16M`, one pass) F1
  averages 8.4 Mbps: the static background and cards are cheap to encode. Quality is
  fine and YouTube re-encodes anyway, so no minimum rate is forced.
- **Validated E2E on F1** (golden `games.json`): 399.02 s (expected 398.92), 1920x1080,
  60/1, H.264 High, one AAC track, 398 MB, ~1 min of Remotion assets + ~2:45 compose on
  an Apple Silicon CPU. Detection takes ~35 s.
- **Piece audio** is padded (`apad`) and every piece is cut with `-t`, so audio and video
  lengths match exactly and the concat demuxer does not drift.
- **Cleanup.** `longform_compose.py` deletes its own work dir
  (`$SHORTS_TMP/longform/compose`) after a successful, validated export unless `--keep`;
  SKILL.md then tells Claude to remove the rest of `$SHORTS_TMP/longform/`.
- **Browser discovery** moved from `render.mjs` into `remotion/browser.mjs`, shared by
  `render.mjs` and `render_longform.mjs` (same lookup order: `REMOTION_BROWSER_EXECUTABLE`,
  then `.remotion/` folders).
- **install.sh** now re-runs `npm install` in the skill dir when `remotion/package.json`
  changed (needed for `simple-icons`).

## Project Structure

```
claude-shorts/
├── SKILL.md                           # 10-step interactive pipeline (Claude Code skill)
├── CLAUDE.md                          # Project-level instructions
├── install.sh                         # Install to ~/.claude/skills/
├── setup.sh                           # Python + Node dependency installer
│
├── scripts/
│   ├── transcribe.py                  # faster-whisper GPU transcription
│   ├── detect_content.py              # MediaPipe content type classifier
│   ├── compute_reframe.py             # Face tracking + cursor tracking + crop
│   ├── snap_boundaries.py             # Audio-aware boundary snapping
│   ├── preflight.sh                   # Input validation + disk space check
│   ├── detect_gpu.sh                  # NVIDIA NVENC detection
│   ├── export.sh                      # Platform-specific FFmpeg encoding
│   ├── longform_lib.py                # Long-form: shared rules + constants (unit-tested)
│   ├── longform_detect.py             # Long-form: games, moves, VAD, review crops
│   ├── longform_plan.py               # Long-form: timeline, naming, chapters
│   └── longform_compose.py            # Long-form: ffmpeg compositing + YouTube encode
│
├── remotion/
│   ├── package.json                   # Remotion v4 + React 19 + Zod
│   ├── render.mjs                     # Bundle-once-render-many orchestrator
│   ├── render_longform.mjs            # Long-form backgrounds, title cards, outro
│   ├── browser.mjs                    # Shared headless-browser discovery
│   ├── remotion.config.ts
│   └── src/
│       ├── Root.tsx                   # Composition registry
│       ├── ShortVideo.tsx             # Main composition
│       ├── types.ts                   # Zod schemas for props
│       ├── components/
│       │   ├── VideoFrame.tsx         # Reframed video with animated crop pan
│       │   ├── Captions.tsx           # Style dispatcher
│       │   ├── BoldCaptions.tsx        # Bold ALL CAPS, pop-in spring
│       │   ├── BounceCaptions.tsx     # Bouncy scale, bright colors
│       │   ├── CleanCaptions.tsx      # Minimal fade-in
│       │   ├── HookOverlay.tsx        # First 3.5s hook text
│       │   └── ProgressBar.tsx        # Bottom progress indicator
│       ├── longform/                  # Synthwave Grid theme, Background, TitleCard, Outro
│       ├── hooks/
│       │   └── useCaptionPages.ts     # @remotion/captions TikTok-style pages
│       └── styles/
│           ├── fonts.ts               # @font-face declarations
│           └── theme.ts               # Color palettes per style
│
└── references/
    ├── scoring-rubric.md              # 5-dimension scoring criteria
    ├── caption-styles.md              # Visual specs + spring configs
    ├── platform-specs.md              # YouTube/TikTok/Instagram encoding
    └── remotion-patterns.md           # Remotion best practices
```

## Caption Styles

| Style | Font | Animation | Best For |
|-------|------|-----------|----------|
| **Bold** | Montserrat Bold | Pop-in spring, yellow active word | Business, education |
| **Bounce** | Bangers | Bouncy scale 70-120-100%, rotating colors | Entertainment, energy |
| **Clean** | Inter Bold | Fade-in opacity, white + shadow | Professional, interviews |

## Platform Export Specs

| Platform | Codec | Bitrate | Audio |
|----------|-------|---------|-------|
| **YouTube Shorts** | H.264 High 4.2 | 12 Mbps | AAC 192k |
| **TikTok** | H.264 | CRF 18, -preset slow | AAC 128k |
| **Instagram Reels** | H.264 High 4.2 | 4.5 Mbps (max 5000k) | AAC 128k |

## Content Type Strategies

| Content Type | Reframe Strategy | Zoom |
|--------------|-----------------|------|
| **Talking-head** | Face-tracked center crop (MediaPipe) | 9:16 exact |
| **Screen recording** | Cursor-tracked pan with moderate zoom | 55% of source width |
| **Podcast** | Dominant speaker tracking | 9:16 exact |

## Dependencies

### Python (installed via `setup.sh`)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) - GPU-accelerated Whisper
- [mediapipe](https://mediapipe.dev/) - Face detection for content classification + reframing
- [numpy](https://numpy.org/) - Array operations for cursor tracking smoothing
- [opencv-python](https://opencv.org/) - Frame differencing for cursor detection

### Node.js (installed via `setup.sh`)
- [Remotion v4](https://remotion.dev/) - React-based video rendering
- [@remotion/captions](https://remotion.dev/docs/captions) - TikTok-style word-level captions
- [React 19](https://react.dev/) - Component framework
- [Zod](https://zod.dev/) - Runtime type validation for props

### Fonts

Caption fonts are bundled from Google Fonts under the [SIL Open Font License](remotion/public/fonts/OFL.txt):
- Montserrat Bold (Bold style)
- Bangers Regular (Bounce style)
- Inter Bold (Clean style)

### System
- [FFmpeg](https://ffmpeg.org/) - Audio extraction, segment cutting, export encoding
- [jq](https://jqlang.github.io/jq/) - JSON processing in shell scripts

## How Segment Scoring Works

Claude scores each candidate on 5 weighted dimensions:

| Dimension | Weight | What Claude Looks For |
|-----------|--------|----------------------|
| Hook Strength | 0.30 | Bold claims, curiosity gaps, value promises, pattern interrupts |
| Standalone Coherence | 0.25 | Makes complete sense without any context from the rest of the video |
| Emotional Intensity | 0.20 | Strong opinions, surprise reveals, humor, passion |
| Value Density | 0.15 | Actionable insights, data points, frameworks per second |
| Payoff Quality | 0.10 | Satisfying conclusion - punchline, reveal, call-to-action |

Final score = weighted sum, scale 0-100. Minimum threshold: 60.

## Support

- **Issues**: [GitHub Issues](https://github.com/AgriciDaniel/claude-shorts/issues)
- **Discussions**: [GitHub Discussions](https://github.com/AgriciDaniel/claude-shorts/discussions)

## License

[MIT](LICENSE)

---

## Author

Built by [Agrici Daniel](https://agricidaniel.com/about) - AI Workflow Architect.

- [Blog](https://agricidaniel.com/blog) - Deep dives on AI marketing automation
- [AI Marketing Hub](https://www.skool.com/ai-marketing-hub) - Free community, 2,800+ members
- [YouTube](https://www.youtube.com/@AgriciDaniel) - Tutorials and demos
- [All open-source tools](https://github.com/AgriciDaniel)
