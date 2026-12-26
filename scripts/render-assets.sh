#!/usr/bin/env bash
# Render the PNG assets from the original SVG sources.
# Needs Node.js and `npm install` (or `npm ci`) at the repository root.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v node >/dev/null 2>&1; then
  echo "render-assets: Node.js is required to render PNG assets from SVG." >&2
  echo "Install Node.js 18+ and run: npm ci" >&2
  exit 1
fi

if [[ ! -d node_modules/@resvg/resvg-js ]]; then
  echo "render-assets: installing npm dev dependencies (npm ci --no-audit --no-fund)..."
  if [[ -f package-lock.json ]]; then
    npm ci --no-audit --no-fund
  else
    npm install --no-audit --no-fund
  fi
fi

node scripts/render-assets.mjs
