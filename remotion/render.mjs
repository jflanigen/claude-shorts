#!/usr/bin/env node
/**
 * Bundle-once-render-many orchestrator for claude-shorts.
 *
 * Bundles the Remotion project once, opens a shared Chrome instance,
 * then renders each approved segment sequentially.
 *
 * Usage:
 *   node render.mjs \
 *     --segments /tmp/claude-shorts/approved_segments.json \
 *     --reframe /tmp/claude-shorts/reframe.json \
 *     --captions /tmp/claude-shorts/transcript.json \
 *     --style bold \
 *     --clips-dir /tmp/claude-shorts/clips/ \
 *     --output-dir /tmp/claude-shorts/render/
 *     [--progress-bar false]   # omit the bottom progress bar overlay
 *
 * Browser: uses $REMOTION_BROWSER_EXECUTABLE if set, else a Chrome Headless
 * Shell found under .remotion/ (see scripts/ensure_browser.sh), else lets
 * Remotion download one.
 *
 * IMPORTANT: Uses selectComposition() before renderMedia() to resolve
 * calculateMetadata (dynamic duration per segment).
 */
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition, openBrowser } from "@remotion/renderer";
import path from "path";
import fs from "fs";
import http from "http";
import { execFileSync } from "child_process";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** Find a previously downloaded chrome-headless-shell binary, or null. */
function findLocalBrowser() {
  if (process.env.REMOTION_BROWSER_EXECUTABLE) {
    return process.env.REMOTION_BROWSER_EXECUTABLE;
  }
  const roots = [
    path.join(__dirname, ".remotion"),
    path.join(__dirname, "node_modules", ".remotion"),
    path.join(__dirname, "..", ".remotion"),
    path.join(process.cwd(), ".remotion"),
  ];
  const walk = (dir, depth) => {
    if (depth > 6) return null;
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return null;
    }
    for (const e of entries) {
      const p = path.join(dir, e.name);
      if (e.isFile() && e.name === "chrome-headless-shell") {
        try {
          fs.accessSync(p, fs.constants.X_OK);
          return p;
        } catch {
          /* not executable, keep looking */
        }
      } else if (e.isDirectory()) {
        const found = walk(p, depth + 1);
        if (found) return found;
      }
    }
    return null;
  };
  for (const r of roots) {
    const found = walk(r, 0);
    if (found) return found;
  }
  return null;
}

function parseArgs() {
  const args = process.argv.slice(2);
  const parsed = {};
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i].replace(/^--/, "");
    parsed[key] = args[i + 1];
  }
  return parsed;
}

async function main() {
  const args = parseArgs();

  const segmentsPath = args.segments;
  const reframePath = args.reframe;
  const captionsPath = args.captions;
  const style = args.style || "bold";
  const clipsDir = args["clips-dir"];
  const outputDir = args["output-dir"] || "/tmp/claude-shorts/render/";

  if (!segmentsPath || !reframePath || !captionsPath || !clipsDir) {
    console.error(JSON.stringify({
      error: "Missing required arguments",
      usage: "node render.mjs --segments FILE --reframe FILE --captions FILE --clips-dir DIR [--style bold|bounce|clean] [--output-dir DIR]",
    }));
    process.exit(1);
  }

  // Load data files
  const segmentsData = JSON.parse(fs.readFileSync(segmentsPath, "utf-8"));
  const reframeData = JSON.parse(fs.readFileSync(reframePath, "utf-8"));
  const transcriptData = JSON.parse(fs.readFileSync(captionsPath, "utf-8"));

  const segments = segmentsData.segments;
  const allCaptions = transcriptData.captions;

  // Ensure output directory exists
  fs.mkdirSync(outputDir, { recursive: true });

  // Start a local HTTP server to serve clip files.
  // Remotion's renderer proxy only supports http/https URLs, not file://.
  const clipServer = http.createServer((req, res) => {
    const filePath = path.join(clipsDir, decodeURIComponent(req.url.slice(1)));
    if (!fs.existsSync(filePath)) {
      res.writeHead(404);
      res.end("Not found");
      return;
    }
    res.writeHead(200, { "Content-Type": "video/mp4" });
    fs.createReadStream(filePath).pipe(res);
  });

  await new Promise((resolve) => clipServer.listen(0, "127.0.0.1", resolve));
  const clipServerPort = clipServer.address().port;
  const clipBaseUrl = `http://127.0.0.1:${clipServerPort}`;
  console.log(JSON.stringify({ action: "clip_server", port: clipServerPort, url: clipBaseUrl }));

  console.log(JSON.stringify({ action: "bundle", status: "starting" }));
  const startBundle = Date.now();

  // Bundle once
  const serveUrl = await bundle({
    entryPoint: path.resolve(__dirname, "src/index.ts"),
  });

  const bundleTime = ((Date.now() - startBundle) / 1000).toFixed(1);
  console.log(JSON.stringify({ action: "bundle", status: "complete", time_sec: bundleTime }));

  // Open shared browser instance
  // Remotion's first-run browser download can hang silently while extracting,
  // so fail loudly with a fix instead of sitting at 0% CPU forever.
  const browserExecutable = findLocalBrowser();
  const BROWSER_TIMEOUT_MS = browserExecutable ? 60_000 : 300_000;
  const browser = await Promise.race([
    openBrowser("chrome", { browserExecutable }),
    new Promise((_, reject) =>
      setTimeout(
        () =>
          reject(
            new Error(
              "Timed out opening the browser (Remotion's browser download/extraction may have stalled). " +
                "Run: bash scripts/ensure_browser.sh   then re-run the render."
            )
          ),
        BROWSER_TIMEOUT_MS
      )
    ),
  ]).catch((err) => {
    console.error(JSON.stringify({ error: String(err.message || err) }));
    process.exit(1);
  });

  const results = [];

  try {
    for (let i = 0; i < segments.length; i++) {
      const seg = segments[i];
      const segId = seg.id ?? (i + 1);
      const clipName = `clip_${String(segId).padStart(2, "0")}.mp4`;
      const clipPath = path.resolve(clipsDir, clipName);
      const outputPath = path.resolve(outputDir, `short_${String(segId).padStart(2, "0")}.mp4`);

      if (!fs.existsSync(clipPath)) {
        console.error(JSON.stringify({ error: `Clip not found: ${clipPath}` }));
        continue;
      }

      // Get reframe data for this clip
      const reframe = reframeData.clips?.[clipName] || {};
      if (!reframe.crop) {
        console.error(JSON.stringify({
          warning: `No reframe data for ${clipName}, using default 9:16 center crop for 1920x1080`,
        }));
      }
      const crop = reframe.crop || { x: 0, y: 0, w: 607, h: 1080 };
      const cropKeyframes = reframe.crop_keyframes || [];

      // Get source resolution from reframe data
      const [srcW, srcH] = (reframe.source_resolution || "1920x1080")
        .split("x")
        .map(Number);

      // Extract captions for this segment's time range (in milliseconds)
      const segStartMs = seg.start * 1000;
      const segEndMs = seg.end * 1000;
      const segCaptions = allCaptions
        .filter((c) => c.startMs >= segStartMs && c.endMs <= segEndMs)
        .map((c) => ({
          text: c.text,
          startMs: c.startMs - segStartMs, // Offset to clip-local time
          endMs: c.endMs - segStartMs,
        }));

      const durationInSeconds = seg.end - seg.start;

      // Match the source frame rate (capped at 60) so motion stays as smooth as the recording
      let fps = 30;
      try {
        const [n, d] = execFileSync("ffprobe", ["-v", "error", "-select_streams", "v:0",
          "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", path.join(clipsDir, clipName)])
          .toString().trim().split("/").map(Number);
        const probed = Math.round(n / (d || 1));
        if (probed >= 1) fps = Math.min(60, probed);
      } catch (e) { /* keep 30 */ }

      const inputProps = {
        clipSrc: `${clipBaseUrl}/${clipName}`,
        sourceWidth: srcW,
        sourceHeight: srcH,
        crop,
        cropKeyframes,
        captions: segCaptions,
        captionStyle: style,
        hookLine1: seg.hook_line1 || "",
        hookLine2: seg.hook_line2 || "",
        showProgressBar: args["progress-bar"] !== "false",
        durationInSeconds,
        fps,
      };

      console.log(JSON.stringify({
        action: "render",
        segment: i + 1,
        total: segments.length,
        duration: `${durationInSeconds.toFixed(1)}s`,
        status: "starting",
      }));

      // Retry once on failure before skipping this segment
      let rendered = false;
      const maxAttempts = 2;
      for (let attempt = 1; attempt <= maxAttempts; attempt++) {
        try {
          const startRender = Date.now();

          // selectComposition resolves calculateMetadata for dynamic duration
          const composition = await selectComposition({
            serveUrl,
            id: "ShortVideo",
            inputProps,
            puppeteerInstance: browser,
          });

          await renderMedia({
            composition,
            serveUrl,
            codec: "h264",
            crf: 18,
            outputLocation: outputPath,
            inputProps,
            puppeteerInstance: browser,
          });

          const renderTime = ((Date.now() - startRender) / 1000).toFixed(1);
          const fileSizeMB = (fs.statSync(outputPath).size / 1024 / 1024).toFixed(1);

          const result = {
            action: "render",
            segment: i + 1,
            output: outputPath,
            duration: `${durationInSeconds.toFixed(1)}s`,
            render_time_sec: renderTime,
            file_size_mb: fileSizeMB,
            status: "complete",
          };

          results.push(result);
          console.log(JSON.stringify(result));
          rendered = true;
          break;
        } catch (renderErr) {
          if (attempt < maxAttempts) {
            console.log(JSON.stringify({
              action: "render",
              segment: i + 1,
              status: "retrying",
              attempt,
              error: renderErr.message,
            }));
          } else {
            console.error(JSON.stringify({
              action: "render",
              segment: i + 1,
              status: "failed",
              error: renderErr.message,
            }));
          }
        }
      }

      if (!rendered) {
        results.push({
          action: "render",
          segment: i + 1,
          output: outputPath,
          status: "failed",
        });
      }
    }
  } finally {
    await browser.close({ silent: true });
    clipServer.close();
  }

  // Final summary
  console.log(JSON.stringify({
    action: "render_complete",
    segments_rendered: results.length,
    total_segments: segments.length,
    output_dir: outputDir,
    results,
  }));
}

main().catch((err) => {
  console.error(JSON.stringify({ error: err.message, stack: err.stack }));
  process.exit(1);
});
