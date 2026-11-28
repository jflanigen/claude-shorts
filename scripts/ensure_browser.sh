#!/usr/bin/env bash
# Ensure the Chrome Headless Shell that Remotion renders with is present.
#
# Remotion downloads it lazily on the first render, and that step can hang
# silently (0% CPU, no output) if the zip extraction stalls. This script does
# the download up front with a timeout, and falls back to unzipping the
# already-downloaded archive by hand.
#
# Usage: bash scripts/ensure_browser.sh
# Prints the absolute path of the browser binary as the last line of stdout.
# render.mjs finds the same binary automatically (or via REMOTION_BROWSER_EXECUTABLE).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMO="$ROOT/remotion"
TIMEOUT_SEC="${BROWSER_SETUP_TIMEOUT:-240}"

search_roots() {
    for d in "$REMO/.remotion" "$REMO/node_modules/.remotion" "$ROOT/.remotion"; do
        [ -d "$d" ] && echo "$d"
    done
}

find_binary() {
    local r
    while IFS= read -r r; do
        find "$r" -type f -name chrome-headless-shell -perm -u+x 2>/dev/null | head -1
    done < <(search_roots) | head -1
}

BIN="$(find_binary)"
if [ -n "$BIN" ]; then
    echo "[Browser] Already present"
    echo "$BIN"
    exit 0
fi

if [ ! -d "$REMO/node_modules" ]; then
    echo "[Browser] ERROR: $REMO/node_modules missing — install Remotion deps first (npm install)" >&2
    exit 1
fi

echo "[Browser] Downloading Chrome Headless Shell (timeout ${TIMEOUT_SEC}s)..."
( cd "$REMO" && npx remotion browser ensure >/tmp/shorts-browser-ensure.log 2>&1 ) &
PID=$!

elapsed=0
while kill -0 "$PID" 2>/dev/null; do
    if [ "$elapsed" -ge "$TIMEOUT_SEC" ]; then
        echo "[Browser] Timed out — stopping download and trying manual extraction"
        pkill -P "$PID" 2>/dev/null || true
        kill "$PID" 2>/dev/null || true
        break
    fi
    sleep 2
    elapsed=$((elapsed + 2))
    # Stop waiting as soon as the binary exists (extraction can finish while the CLI lingers)
    if [ -n "$(find_binary)" ]; then
        kill "$PID" 2>/dev/null || true
        break
    fi
done

BIN="$(find_binary)"

if [ -z "$BIN" ]; then
    # Fallback: the zip was downloaded but extraction stalled. Unzip by hand.
    ZIP=""
    while IFS= read -r r; do
        ZIP="$(find "$r" -type f -name 'chrome-headless-shell-*.zip' 2>/dev/null | head -1)"
        [ -n "$ZIP" ] && break
    done < <(search_roots)

    if [ -n "$ZIP" ]; then
        DEST="$(dirname "$ZIP")/manual"
        echo "[Browser] Extracting $ZIP manually..."
        rm -rf "$DEST" && mkdir -p "$DEST" && unzip -q "$ZIP" -d "$DEST"
        BIN="$(find "$DEST" -type f -name chrome-headless-shell 2>/dev/null | head -1)"
        [ -n "$BIN" ] && chmod +x "$BIN"
    fi
fi

if [ -z "$BIN" ]; then
    echo "[Browser] ERROR: could not set up Chrome Headless Shell. See /tmp/shorts-browser-ensure.log" >&2
    echo "          Alternative: set REMOTION_BROWSER_EXECUTABLE to a Chrome/Chromium binary." >&2
    exit 1
fi

echo "[Browser] Ready"
echo "$BIN"
