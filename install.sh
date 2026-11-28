#!/usr/bin/env bash
# Install claude-shorts skill to ~/.claude/skills/
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$HOME/.claude/skills/shorts"

echo "=== Installing shorts skill ==="

# Create skill directory
mkdir -p "$SKILL_DIR"
mkdir -p "$SKILL_DIR/scripts"
mkdir -p "$SKILL_DIR/references"
mkdir -p "$SKILL_DIR/remotion"

# Copy SKILL.md (the skill definition)
cp "$SCRIPT_DIR/SKILL.md" "$SKILL_DIR/SKILL.md"

# Copy scripts
for f in "$SCRIPT_DIR"/scripts/*.sh "$SCRIPT_DIR"/scripts/*.py; do
    [ -f "$f" ] && cp "$f" "$SKILL_DIR/scripts/"
done

# Make scripts executable
chmod +x "$SKILL_DIR"/scripts/*.sh 2>/dev/null || true
chmod +x "$SKILL_DIR"/scripts/*.py 2>/dev/null || true

# Copy references
for f in "$SCRIPT_DIR"/references/*.md; do
    [ -f "$f" ] && cp "$f" "$SKILL_DIR/references/"
done

# Copy Remotion project (excluding node_modules)
PKG_CHANGED="false"
if ! cmp -s "$SCRIPT_DIR/remotion/package.json" "$SKILL_DIR/remotion/package.json"; then
    PKG_CHANGED="true"
fi
rsync -a --exclude='node_modules' --exclude='.remotion' \
    "$SCRIPT_DIR/remotion/" "$SKILL_DIR/remotion/"

# The skill runs from $SKILL_DIR, so Remotion's dependencies must be installed there
# (preflight checks $SKILL_DIR/remotion/node_modules).
if [ ! -d "$SKILL_DIR/remotion/node_modules" ] || [ "$PKG_CHANGED" = "true" ]; then
    echo "Installing Remotion dependencies into $SKILL_DIR/remotion ..."
    (cd "$SKILL_DIR/remotion" && npm install --silent 2>&1 | tail -1)
fi

echo ""
echo "Installed to: $SKILL_DIR"
echo ""
echo "Files copied:"
find "$SKILL_DIR" -type f | sort | while read -r f; do
    echo "  ${f#$SKILL_DIR/}"
done
echo ""
echo "Next steps:"
echo "  1. Run 'bash setup.sh' to install Python deps + the render browser (if not done)"
echo "  2. Use /shorts in Claude Code to start the interactive pipeline"
