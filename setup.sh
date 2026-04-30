#!/usr/bin/env bash
# funnel-capture-with-browse setup
# Builds the browse binary from source and installs Chromium.
# Run once before first use: bash setup.sh

set -e

SKILL_DIR="$(cd "$(dirname "$0")" && pwd)"
BROWSE_DIR="$SKILL_DIR/browse"
BINARY="$BROWSE_DIR/dist/browse"

# ── Already built? ────────────────────────────────────────────────────────────
if [ -x "$BINARY" ]; then
  echo "✅  browse binary already exists at $BINARY"
  exit 0
fi

# ── Check for bun ─────────────────────────────────────────────────────────────
if ! command -v bun >/dev/null 2>&1; then
  echo "❌  bun is required to build the browse binary."
  echo ""
  echo "    Install bun (30 seconds):"
  echo "      curl -fsSL https://bun.sh/install | bash"
  echo ""
  echo "    Then re-run: bash setup.sh"
  exit 1
fi

echo "📦  Installing browse dependencies..."
cd "$BROWSE_DIR"
bun install --frozen-lockfile 2>/dev/null || bun install

echo "🔨  Compiling browse binary (this takes ~15 seconds)..."
mkdir -p dist
bun build --compile src/cli.ts --outfile dist/browse

echo "🌐  Installing Chromium (~170MB, one-time download)..."
bunx playwright install chromium

echo ""
echo "✅  Setup complete!"
echo "    Binary: $BINARY"
echo ""
echo "    Add this to ~/.claude/settings.json → permissions → allow:"
echo "    \"Bash($BINARY *)\""
