#!/usr/bin/env python3
# Sentra — a self-hosted household AI stack.
# Copyright (C) 2026 Tony Scott
# SPDX-License-Identifier: GPL-3.0-or-later
#
"""
Reference voice endpoint — a minimal, readable implementation.

Pipeline:  audio in  ->  ASR  ->  sentra-router  ->  TTS  ->  audio out

This is a REFERENCE, not a product. It favours clarity over cleverness, and the
ASR/TTS functions are stubs you replace. Everything security-relevant that is easy
to forget — auth, rate limiting, a hard timeout, reading the persona per request —
is implemented, because those are the parts that bite when they are missing.

    cp config.example.json config.json   # then edit
    VOICE_ENDPOINT_TOKEN=$(openssl rand -hex 32) python3 voice-endpoint.example.py

Requires: flask, requests   (pip install flask requests)
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from pathlib import Path

import requests
from flask import Flask, Response, jsonify, request

CONFIG_PATH = Path(os.environ.get("VOICE_CONFIG", "config.json"))
app = Flask(__name__)

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

if not CONFIG_PATH.is_file():
    raise SystemExit(f"config not found: {CONFIG_PATH} — copy config.example.json first")

CFG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

AUTH_TOKEN = os.environ.get(CFG["endpoint"]["auth_token_env"], "")
if not AUTH_TOKEN:
    # Fail closed. An unauthenticated voice endpoint can read files and write to
    # your to-do inbox — it must never run open by accident.
    raise SystemExit(
        f"{CFG['endpoint']['auth_token_env']} is not set; refusing to start. "
        "Generate one with: openssl rand -hex 32"
    )


# --------------------------------------------------------------------------
# Rate limiting — one accepted request costs ASR + a model call + TTS
# --------------------------------------------------------------------------

class RateLimiter:
    """Sliding-window limiter. Thread-safe; one shared window is enough here."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window = window_seconds
        self._hits: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._hits and now - self._hits[0] > self.window:
                self._hits.popleft()
            if len(self._hits) >= self.max_requests:
                return False
            self._hits.append(now)
            return True


LIMITER = RateLimiter(
    CFG["rate_limit"]["max_requests"], CFG["rate_limit"]["window_seconds"]
)


# --------------------------------------------------------------------------
# ASR / TTS — REPLACE THESE
# --------------------------------------------------------------------------

def transcribe(audio: bytes, cfg: dict) -> str:
    """
    Speech to text. REPLACE with your ASR.

    Contract: takes raw audio bytes, returns the transcript as a plain string.
    Keep it synchronous — the caller already enforces the request budget.
    """
    raise NotImplementedError(
        "wire up your ASR here (contract: bytes -> transcript string)"
    )


def synthesise(text: str, cfg: dict) -> bytes:
    """
    Text to speech. REPLACE with your TTS.

    Contract: takes the reply text, returns audio bytes in cfg['tts']['format'].
    """
    raise NotImplementedError(
        "wire up your TTS here (contract: text -> audio bytes)"
    )


# --------------------------------------------------------------------------
# Persona + router
# --------------------------------------------------------------------------

def load_persona(cfg: dict) -> str:
    """
    Read the persona fresh on every request.

    Deliberately not cached: the prompt file is the source of truth, and a voice
    surface whose prompt silently diverges from the repo is a debugging nightmare.
    The file is small; the read is cheap.
    """
    path = Path(__file__).parent / cfg["surface"]["persona_path"]
    if not path.is_file():
        raise FileNotFoundError(f"persona not found: {path} (run prompts/personas/voice-build.py)")
    return path.read_text(encoding="utf-8")


def ask_router(transcript: str, cfg: dict) -> str:
    """
    Send the transcript to sentra-router.

    Routing through the router (rather than straight to a provider) means the voice
    surface inherits the same tiering and the same privacy gates as every other
    channel. Going direct would bypass them.
    """
    key = os.environ.get(cfg["router"]["api_key_env"], "")
    if not key:
        raise RuntimeError(f"{cfg['router']['api_key_env']} is not set")

    body = {
        "model": cfg["router"]["model"],
        "max_tokens": cfg["router"]["max_tokens"],
        "messages": [
            {"role": "system", "content": load_persona(cfg)},
            # Capability honesty: the persona is told what is true for THIS device,
            # so it never claims a capability it does not have.
            {
                "role": "system",
                "content": (
                    f"Device state: tools_enabled={cfg['surface']['tools_enabled']}, "
                    f"write_access={cfg['surface']['write_access']}. "
                    "Never claim a capability you may not have, and never deny one you do."
                ),
            },
            {"role": "user", "content": transcript},
        ],
    }

    resp = requests.post(
        f"{cfg['router']['url'].rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=body,
        timeout=cfg["router"]["timeout_seconds"],
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

def authorised(req) -> bool:
    header = req.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return False
    # Constant-time compare: the token is long-lived, so a timing oracle is worth closing.
    import hmac

    return hmac.compare_digest(header[7:], AUTH_TOKEN)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "surface": CFG["surface"]["name"]})


@app.post("/voice")
def voice():
    if not authorised(request):
        return jsonify({"error": "unauthorised"}), 401

    if not LIMITER.allow():
        return jsonify({"error": "rate limited"}), 429

    audio = request.get_data()
    if not audio:
        return jsonify({"error": "no audio body"}), 400

    try:
        transcript = transcribe(audio, CFG)
        if not transcript.strip():
            return jsonify({"error": "no speech detected"}), 422
        reply = ask_router(transcript, CFG)
        out = synthesise(reply, CFG)
    except NotImplementedError as exc:
        return jsonify({"error": "not configured", "detail": str(exc)}), 501
    except requests.HTTPError as exc:
        # Surface the upstream status plainly; do not leak the upstream body
        # (it may echo request content).
        return jsonify({"error": "router error", "status": exc.response.status_code}), 502
    except Exception as exc:  # noqa: BLE001 — a voice surface must never 500 silently
        return jsonify({"error": "internal", "detail": type(exc).__name__}), 500

    fmt = CFG["tts"]["format"]
    return Response(out, mimetype=f"audio/{fmt}")


if __name__ == "__main__":
    host = CFG["endpoint"]["host"]
    port = CFG["endpoint"]["port"]
    print(f"voice endpoint: http://{host}:{port}  surface={CFG['surface']['name']}")
    if host not in ("127.0.0.1", "localhost"):
        print("WARNING: bound beyond localhost — make sure a tunnel/auth sits in front.")
    app.run(host=host, port=port, threaded=True)
