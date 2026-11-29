#!/usr/bin/env node
/**
 * Render the static long-form (YouTube) assets from timeline.json:
 *   bg_game_N.png   per-game background (Elo meter at that game's pre-game Elo)
 *   title_N.mp4     3 s title card per game (no audio; compose adds silence)
 *   outro.mp4       15 s outro (final Elo)
 *
 * Usage:
 *   node render_longform.mjs --timeline $SHORTS_TMP/longform/timeline.json \
 *        --out-dir $SHORTS_TMP/longform/assets/
 *
 * Progress lines go to stderr; one JSON summary object goes to stdout.
 * Browser discovery is shared with render.mjs (browser.mjs). No network access needed:
 * fonts are bundled in public/fonts/.
 */
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, renderStill, selectComposition } from "@remotion/renderer";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { findLocalBrowser } from "./browser.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const log = (o) => console.error(JSON.stringify(o));

function parseArgs() {
  const a = process.argv.slice(2);
  const out = {};
  for (let i = 0; i < a.length; i++) {
    if (!a[i].startsWith("--")) continue;
    const k = a[i].slice(2);
    const v = a[i + 1] && !a[i + 1].startsWith("--") ? a[++i] : "true";
    out[k] = v;
  }
  return out;
}

async function main() {
  const args = parseArgs();
  if (!args.timeline) {
    console.log(JSON.stringify({ error: "Usage: node render_longform.mjs --timeline FILE --out-dir DIR" }));
    process.exit(1);
  }
  const timeline = JSON.parse(fs.readFileSync(args.timeline, "utf-8"));
  const outDir = path.resolve(
    args["out-dir"] || path.join(process.env.SHORTS_TMP || "/tmp/claude-shorts", "longform", "assets"),
  );
  fs.mkdirSync(outDir, { recursive: true });

  const seriesType = timeline.series_type;
  const titles = timeline.pieces.filter((p) => p.kind === "title");
  const outro = timeline.pieces.find((p) => p.kind === "outro");
  const bgByGame = new Map();
  for (const p of timeline.pieces) {
    if (p.kind === "game" && !bgByGame.has(p.game_index)) bgByGame.set(p.game_index, p.elo ?? null);
  }

  log({ action: "render_longform", stage: "bundle", status: "starting" });
  const t0 = Date.now();
  const serveUrl = await bundle({ entryPoint: path.resolve(__dirname, "src/index.ts") });
  log({ action: "render_longform", stage: "bundle", status: "complete", sec: (Date.now() - t0) / 1000 });

  const browserExecutable = findLocalBrowser();
  const timeoutMs = browserExecutable ? 60_000 : 300_000;
  const browser = await Promise.race([
    openBrowser("chrome", { browserExecutable }),
    new Promise((_, rej) =>
      setTimeout(
        () => rej(new Error("Timed out opening the browser. Run: bash scripts/ensure_browser.sh")),
        timeoutMs,
      ),
    ),
  ]).catch((err) => {
    console.log(JSON.stringify({ error: String(err.message || err) }));
    process.exit(1);
  });

  const results = { backgrounds: [], titles: [], outro: null };
  const pick = async (id, inputProps) =>
    selectComposition({ serveUrl, id, inputProps, puppeteerInstance: browser });

  try {
    for (const [gi, elo] of bgByGame) {
      const inputProps = { elo, seriesType };
      const output = path.join(outDir, `bg_game_${gi}.png`);
      const composition = await pick("LongformBackground", inputProps);
      await renderStill({
        composition, serveUrl, inputProps, output, imageFormat: "png", frame: 0,
        puppeteerInstance: browser,
      });
      results.backgrounds.push({ game_index: gi, elo, file: output });
      log({ action: "render_longform", stage: "background", game_index: gi, file: output });
    }

    for (const t of titles) {
      const inputProps = { seriesType, episode: timeline.episode, gameIndex: t.game_index, elo: t.elo ?? null };
      const output = path.join(outDir, `title_${t.game_index}.mp4`);
      const composition = await pick("LongformTitle", inputProps);
      await renderMedia({
        composition, serveUrl, inputProps, outputLocation: output, codec: "h264", crf: 12,
        muted: true, imageFormat: "jpeg", jpegQuality: 95, puppeteerInstance: browser,
      });
      results.titles.push({ game_index: t.game_index, file: output });
      log({ action: "render_longform", stage: "title", game_index: t.game_index, file: output });
    }

    if (outro) {
      const inputProps = { elo: outro.elo ?? null, seriesType, episode: timeline.episode };
      const output = path.join(outDir, "outro.mp4");
      const composition = await pick("LongformOutro", inputProps);
      await renderMedia({
        composition, serveUrl, inputProps, outputLocation: output, codec: "h264", crf: 12,
        muted: true, imageFormat: "jpeg", jpegQuality: 95, puppeteerInstance: browser,
      });
      results.outro = { file: output };
      log({ action: "render_longform", stage: "outro", file: output });
    }
  } catch (err) {
    console.log(JSON.stringify({ error: String(err.message || err), stack: err.stack }));
    await browser.close({ silent: true });
    process.exit(1);
  }
  await browser.close({ silent: true });

  console.log(JSON.stringify({
    action: "render_longform", out_dir: outDir, elapsed_sec: (Date.now() - t0) / 1000, ...results,
  }, null, 2));
}

main().catch((err) => {
  console.log(JSON.stringify({ error: err.message, stack: err.stack }));
  process.exit(1);
});
