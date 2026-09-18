#!/bin/bash
# =============================================================================
# Open WebUI Post-Rebuild Restoration Script
# Run this after ANY docker container rebuild/recreate on the webui host.
#
# Usage (from Proxmox host the host — curl-to-:8001 is BROKEN, use pct):
#   pct pull 111 /srv/owui-post-rebuild.sh /root/owui-post-rebuild.sh
#   pct push 110 /root/owui-post-rebuild.sh /tmp/owui-post-rebuild.sh
#   pct exec 110 -- bash /tmp/owui-post-rebuild.sh
#
# This script re-applies all manual modifications that don't survive
# a Docker container rebuild. Add new items to the relevant section
# as they're identified.
# =============================================================================

set -euo pipefail

CONTAINER_NAME="${1:-openwebui}"
echo "=== OWUI Post-Rebuild Restoration ==="
echo "Container: $CONTAINER_NAME"
echo "Time: $(date)"
echo ""

# ---------------------------------------------------------------------------
# SECTION 1: Playwright / Chromium System Libraries
# Purpose: fetch_url tool uses Playwright Chromium headless browser.
#          Without these libs, every fetch_url call fails with:
#          "error while loading shared libraries: libnspr4.so"
# ---------------------------------------------------------------------------
echo "[1/4] Installing Playwright/Chromium system libraries..."
docker exec "$CONTAINER_NAME" apt-get update -qq
docker exec "$CONTAINER_NAME" apt-get install -y --no-install-recommends \
  libnspr4 \
  libnss3 \
  libasound2 \
  libatk1.0-0 \
  libatk-bridge2.0-0 \
  libcups2 \
  libxkbcommon0 \
  libxcomposite1 \
  libxdamage1 \
  libxrandr2 \
  libgbm1 \
  libpango-1.0-0 \
  libcairo2 \
  libxss1
echo "  ✅ Chromium libraries installed"
echo ""

# ---------------------------------------------------------------------------
# SECTION 2: memory_core.py Patch (Multi-User Memory Isolation)
# Purpose: Patches the memory system to isolate Paul (non-household) users
#          from household-scoped memories. Without this, Paul can see
#          Tony+the household member's household memories.
# Source: /srv/memory-rebuild/legacy/memory_core_real.py (pre-patch backup)
# Patched file: /app/backend/data/memory_core.py inside container
# ---------------------------------------------------------------------------
echo "[2/4] Checking memory_core.py patch status..."
if docker exec "$CONTAINER_NAME" grep -q "HOUSEHOLD_MEMBER_IDS" /app/backend/data/memory_core.py 2>/dev/null; then
  echo "  ⚠️  memory_core.py already patched — skipping"
else
  echo "  Applying memory_core.py multi-user isolation patch..."
  # STAGE the patched file first (curl-to-:8001 is BROKEN):
  #   pct pull 111 /srv/memory-rebuild/memory_core_patched.py /root/memory_core_patched.py
  #   pct push 110 /root/memory_core_patched.py /tmp/memory_core_patched.py
  if [ -s /tmp/memory_core_patched.py ]; then
    docker exec "$CONTAINER_NAME" cp /app/backend/data/memory_core.py /app/backend/data/memory_core.py.bak.$(date +%Y%m%d)
    docker cp /tmp/memory_core_patched.py "$CONTAINER_NAME":/tmp/memory_core_patched.py
    docker exec "$CONTAINER_NAME" cp /tmp/memory_core_patched.py /app/backend/data/memory_core.py
    echo "  ✅ memory_core.py patched (backup saved)"
  else
    echo "  ❌ ERROR: /tmp/memory_core_patched.py not staged on the webui host."
    echo "     Stage it first (pct pull 111 + pct push 110 — see note above)."
  fi
fi
echo ""

# ---------------------------------------------------------------------------
# SECTION 3: STT Wordlist (Sentra/Centra homophone normalization)
# Purpose: Copy the STT wordlist into the container so the Memory Filter
#          v5.2 wordlist normalizer has its data file.
# Source: /srv/memory-rebuild/wordlist.txt (the sandbox host)
# Runtime path: /app/backend/data/wordlist.txt (matches OWUI_DATA_PATH)
# ---------------------------------------------------------------------------
echo "[3/4] Copying STT wordlist into container..."
if [ -s /tmp/wordlist.txt ]; then
  docker cp /tmp/wordlist.txt "$CONTAINER_NAME":/app/backend/data/wordlist.txt
  echo "  ✅ wordlist.txt copied"
else
  echo "  ⚠️  /tmp/wordlist.txt not staged — stage via:"
  echo "     pct pull 111 /srv/memory-rebuild/wordlist.txt /root/wordlist.txt"
  echo "     pct push 110 /root/wordlist.txt /tmp/wordlist.txt"
fi
echo ""

# ---------------------------------------------------------------------------
# SECTION 4: Restart Container (pick up all changes)
# ---------------------------------------------------------------------------
echo "[4/4] Restarting container to apply changes..."
docker restart "$CONTAINER_NAME"
echo "  ✅ Container restarted"
echo ""

echo "=== Post-Rebuild Restoration Complete ==="
echo "Verify with:"
echo "  docker exec $CONTAINER_NAME python3 -c 'import playwright; print(\"playwright OK\")'"
echo "  docker exec $CONTAINER_NAME grep HOUSEHOLD_MEMBER_IDS /app/backend/data/memory_core.py"
echo ""
echo "NOTE: If you've added new manual changes to the container, add them"
echo "to this script so they're automatically restored on next rebuild."
echo "Script location: /srv/owui-post-rebuild.sh (the sandbox host)"
