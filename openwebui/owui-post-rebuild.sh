#!/usr/bin/env bash
# Sentra — a self-hosted household AI stack.
# Copyright (C) 2026 Tony Scott
# SPDX-License-Identifier: GPL-3.0-or-later
#
# =============================================================================
# Post-rebuild restoration script
#
# A Docker container rebuild discards everything applied to the running
# container that is not in the image or on a mounted volume. This script
# re-applies those changes so a rebuild is not a silent regression.
#
# Run it on the host that runs the Open WebUI container, AFTER a rebuild:
#   bash owui-post-rebuild.sh [container_name]     # default: openwebui
#
# Add new items to the relevant section as they are identified. The value of
# this file is entirely in it being complete.
# =============================================================================

set -euo pipefail

CONTAINER_NAME="${1:-openwebui}"
echo "=== Post-Rebuild Restoration ==="
echo "Container: $CONTAINER_NAME"
echo "Time: $(date)"
echo ""

# ---------------------------------------------------------------------------
# SECTION 1: Headless-browser system libraries
# Purpose: the fetch_url tool drives a headless Chromium. Without these shared
#          libraries every fetch fails with "error while loading shared
#          libraries: libnspr4.so".
# ---------------------------------------------------------------------------
echo "[1/3] Installing Chromium/Playwright system libraries..."
docker exec "$CONTAINER_NAME" apt-get update -qq
docker exec "$CONTAINER_NAME" apt-get install -y --no-install-recommends \
  libnspr4 libnss3 libasound2 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
  libxkbcommon0 libxcomposite1 libxdamage1 libxrandr2 libgbm1 \
  libpango-1.0-0 libcairo2 libxss1
echo "  ✅ Chromium libraries installed"
echo ""

# ---------------------------------------------------------------------------
# SECTION 2: Mounted plugin core (memory / privacy patch)
# Purpose: the memory core is bind-mounted from the repo. If you maintain a
#          locally patched variant of memory_core.py, stage it at
#          /tmp/memory_core_patched.py and it will be applied here.
#          Skip this section entirely if you run the repo copy unmodified.
# ---------------------------------------------------------------------------
echo "[2/3] Checking for a staged memory_core patch..."
if [ -s /tmp/memory_core_patched.py ]; then
  docker exec "$CONTAINER_NAME" cp /app/backend/data/memory_core.py \
    "/app/backend/data/memory_core.py.bak.$(date +%Y%m%d)" 2>/dev/null || true
  docker cp /tmp/memory_core_patched.py "$CONTAINER_NAME":/tmp/memory_core_patched.py
  docker exec "$CONTAINER_NAME" cp /tmp/memory_core_patched.py /app/backend/data/memory_core.py
  echo "  ✅ memory_core.py patched (backup saved)"
else
  echo "  -- no patch staged at /tmp/memory_core_patched.py — nothing to do"
fi
echo ""

# ---------------------------------------------------------------------------
# SECTION 3: STT wordlist
# Purpose: the memory filter's wordlist normaliser reads its data file from the
#          container data dir. Stage it at /tmp/wordlist.txt to restore it.
# Source of truth: memory-plugin/wordlist.txt in this repo.
# ---------------------------------------------------------------------------
echo "[3/3] Copying STT wordlist into the container..."
if [ -s /tmp/wordlist.txt ]; then
  docker cp /tmp/wordlist.txt "$CONTAINER_NAME":/app/backend/data/wordlist.txt
  echo "  ✅ wordlist.txt copied"
else
  echo "  -- no wordlist staged at /tmp/wordlist.txt — nothing to do"
  echo "     (stage it with: docker cp memory-plugin/wordlist.txt <container>:/tmp/wordlist.txt)"
fi
echo ""

echo "=== Done ==="
echo "Verify:"
echo "  docker exec $CONTAINER_NAME python3 -c 'import playwright; print(\"playwright OK\")'"
echo "  docker exec $CONTAINER_NAME cat /app/backend/data/wordlist.txt | head"
echo ""
echo "NOTE: if you add a new manual change to the container, add it to this"
echo "script too — otherwise the next rebuild silently drops it."
