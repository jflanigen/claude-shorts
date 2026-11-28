/**
 * Shared Chrome Headless Shell discovery for render.mjs and render_longform.mjs.
 * Uses $REMOTION_BROWSER_EXECUTABLE if set, else a binary under .remotion/ (see
 * scripts/ensure_browser.sh), else null (Remotion downloads one).
 */
import path from "path";
import fs from "fs";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** Find a previously downloaded chrome-headless-shell binary, or null. */
export function findLocalBrowser() {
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
