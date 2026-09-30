#!/usr/bin/env bash
# Sentra — a self-hosted household AI stack.
# Copyright (C) 2026 Tony Scott
# SPDX-License-Identifier: GPL-3.0-or-later

# build.sh — one-command bring-up for Sentra (Docker)
# Usage: ./build.sh
set -euo pipefail

cd "$(dirname "$0")"

log() { echo -e "\n\033[1;32m==> $*\033[0m"; }
warn() { echo -e "\033[1;33m⚠️  $*\033[0m"; }
die() { echo -e "\033[1;31mERROR: $*\033[0m" >&2; exit 1; }

# ─── 1. Preflight ────────────────────────────────────────────
log "Preflight checks"
command -v docker >/dev/null 2>&1 || die "docker not found — install Docker first"
docker compose version >/dev/null 2>&1 || die "docker compose plugin not found"
docker info >/dev/null 2>&1 || die "docker daemon not running — start it and retry"

# ─── 2. .env ─────────────────────────────────────────────────
if [[ ! -f .env ]]; then
  cp .env.example .env
  log "Created .env from .env.example"
fi
if grep -q 'OPENROUTER_API_KEY=sk-or-v1-xxxxxxxx' .env 2>/dev/null; then
  warn "OPENROUTER_API_KEY is still the placeholder — cloud tiers won't work until you set a real key in .env"
fi
if grep -q 'ROUTER_API_KEY=change-me' .env 2>/dev/null; then
  warn "ROUTER_API_KEY is still 'change-me' — set it to a random string (openssl rand -hex 24)"
fi

# ─── 3. Memory plugin (vendored in this repo) ────────────────
# The plugin ships IN this repo under memory-plugin/ — there is no clone step.
if [[ ! -f memory-plugin/memory_core.py ]]; then
  die "memory-plugin/memory_core.py is missing — the plugin is vendored, so re-clone this repo"
fi
log "Memory plugin present (vendored: memory-plugin/)"

# ─── 4. Shared data dirs ─────────────────────────────────────
mkdir -p data/sandbox
log "Ensured data/sandbox exists (shared project dir + exec sandbox)"

# ─── 5. Build + up ───────────────────────────────────────────
log "Building images and starting containers"
docker compose up -d --build

# ─── 6. Post-boot config ─────────────────────────────────────
log "Running post-boot config (init.sh)"
./init.sh
