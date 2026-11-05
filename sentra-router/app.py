"""
Sentra Router v2 — thin FastAPI OpenAI-compatible reverse proxy.

Budget model router: routes each request to the cheapest capable tier via
heuristics (NO LLM classifier). Supersedes the hybrid pipe as the real budget
router.

Endpoints:
    GET  /v1/models            — list the 5 router model ids (OWUI discovery)
    POST /v1/chat/completions  — classify -> route -> fallback -> spend log
    GET  /health               — liveness
    GET  /spend/summary        — READ-ONLY spend roll-up per tier (requests, share,
                                 tokens, cost, latency, fallbacks). Added 2026-09-19
                                 (maintainer: "Go 2") — answers "what % of requests went to
                                 each model" without shelling into the container.

Config: single edit point at config.json (CONFIG_PATH env). NEVER edit code
for a model/provider swap — edit config.json, re-deploy, probe.

Auth: Bearer ROUTER_API_KEY (env) on all /v1/* routes. If ROUTER_API_KEY is
unset the app runs in open dev mode (warns) until the .env is configured.
"""
import json
import os
import re
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------

CONFIG_PATH = os.environ.get("CONFIG_PATH", "/app/config.json")
ROUTER_API_KEY = os.environ.get("ROUTER_API_KEY", "")

_config: Optional[dict] = None


def cfg() -> dict:
    global _config
    if _config is None:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            _config = json.load(f)
    return _config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def est_tokens(text: str) -> int:
    """Naive token estimate: ~4 chars/token (English). Tunable via config thresholds."""
    return max(1, len(text) // 4) if text else 0


def extract_message_text(messages: list) -> str:
    """Flatten all message content into one string for heuristic checks."""
    parts: list[str] = []
    for m in messages or []:
        c = m.get("content")
        if isinstance(c, str):
            parts.append(c)
        elif isinstance(c, list):
            for item in c:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(item.get("text", ""))
        elif c is None:
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                parts.append(fn.get("name", ""))
                parts.append(str(fn.get("arguments", "")))
    return "\n".join(parts)


def prompt_tokens(body: dict) -> int:
    text = extract_message_text(body.get("messages", []))
    for m in body.get("messages", []):
        if m.get("role") == "system" and isinstance(m.get("content"), str):
            text += m["content"]
    return est_tokens(text)


def conversation_messages(body: dict) -> list:
    """Non-system messages only: history + newest message.

    System messages (Sentra persona + memory-recall injection) are a large
    ~constant overhead present on every request and must NOT influence routing
    heuristics — the persona itself contains the words 'python', 'docker',
    etc. Added 2026-09-13: is_code() was matching the system prompt, forcing
    every request to the code tier.
    """
    return [m for m in body.get("messages", []) if m.get("role") != "system"]


def conversation_tokens(body: dict) -> int:
    """Tokens of the conversation only — history + newest message.

    EXCLUDES system messages (Sentra persona + memory-recall injection) and
    tool schemas, which are a large ~constant overhead (~20k tokens) on EVERY
    request. "Short chat" is measured against the conversation alone: testing
    total prompt_tokens against a small threshold is unreachable, because the
    fixed overhead always exceeds it.

    Added 2026-09-12 — local tier was never selected (mem_4891).
    """
    return est_tokens(extract_message_text(conversation_messages(body)))


def has_image(messages: list) -> bool:
    for m in messages or []:
        c = m.get("content")
        if isinstance(c, list):
            for item in c:
                if isinstance(item, dict):
                    if "image" in item.get("type", "") or "image_url" in item:
                        return True
        elif isinstance(c, str):
            if c.startswith("data:image/") or "![image]" in c:
                return True
    return False


def is_code(messages: list, clf: dict) -> bool:
    text = extract_message_text(messages).lower()
    for marker in clf.get("code_fence_markers", []):
        if marker in text:
            return True
    for kw in clf.get("code_keywords", []):
        if kw in text:
            return True
    return False


def is_internal_task(body: dict, clf: dict) -> bool:
    """OWUI internal tasks (title/tags/autocomplete): non-stream, small, JSON-ish."""
    if body.get("stream", False) is not False:
        return False
    tok = conversation_tokens(body)
    if tok > clf.get("short_chat_token_limit", 4000):
        return False
    text = extract_message_text(conversation_messages(body)).lower()
    return "json" in text


def newest_user_text(messages: list) -> str:
    """Text of the newest user-role message only (the new input).

    The privacy gate scans ONLY the new user input — never the full history.
    A secret already in history was already sent upstream in a prior turn, and
    scanning the full history causes a permanent per-conversation lockout (any
    hex hash / git SHA anywhere in the thread trips the gate on every later turn).
    """
    for m in reversed(messages or []):
        if m.get("role") != "user":
            continue
        c = m.get("content")
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            parts = []
            for item in c:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(item.get("text", ""))
            return "\n".join(parts)
    return ""


def luhn_valid(pan: str) -> bool:
    r"""Luhn algorithm for credit-card number validation.

    Returns True only for 16-digit numbers that pass the checksum.
    This prevents false positives on tweet IDs, order numbers, and other
    long numeric strings that happen to match \d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}.
    """
    digits = [int(c) for c in pan if c.isdigit()]
    if len(digits) != 16:
        return False
    checksum = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0


def find_secret(text: str, patterns: list) -> Optional[str]:
    """Return the first matching secret pattern, or None.

    Credit-card-like patterns (16 digits) are Luhn-validated to avoid
    false positives on tweet IDs, order numbers, and other long numeric
    strings that happen to contain 16-digit substrings.
    """
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if not m:
            continue
        # If this looks like a credit-card pattern (16-digit groups),
        # run the Luhn check to avoid false positives.
        matched_text = m.group(0)
        digits_only = re.sub(r"[^0-9]", "", matched_text)
        if len(digits_only) == 16:
            if not luhn_valid(digits_only):
                continue  # not a real PAN, keep scanning
        return p
    return None


def has_tools(body: dict) -> bool:
    return bool(body.get("tools"))


def tier_label(tier_key: str, tier: dict) -> str:
    model = tier.get("model", "")
    if tier_key == "local":
        return "local"
    return model.split("/")[-1] if "/" in model else model


def _capability_line(tier_key: str, is_fallback: bool, reason: str = "") -> str:
    """The one line that tells the MODEL which tier is answering it, and WHY.

    Added 2026-11-04 (mem_10057 / mem_10060). The existing served_model_notice status
    line informs the HUMAN: it is emitted DOWNSTREAM to OWUI and deliberately kept out
    of the model's context (see _served_status_line). Nothing told the model anything,
    so an identical static system prompt ran on every tier — a tier with vision=NO would
    still be handed an image task and fail at the provider.

    `reason` added the same day, from the acceptance test: asked *why* it had been routed
    to `std`, that tier guessed the >150K-token rule with "confidence medium" — the alias
    had in fact been forced. A WHAT without a WHY is a gap a model fills with a confident
    wrong answer. The reason is already computed by the caller and logged; passing it
    costs no new logic and ~10 tokens.

    FACTS ONLY — no quality claim. A self-report of competence injected into every prompt
    would be three failures at once: an unverifiable claim, a persona in disguise
    (SPEC.md §6 "single agent, many channels, no personas"), and a self-flattery vector.
    Constraints are useful even unverified (they stop the model accepting work it cannot
    do); compliments are just bias. Detail lives in the deployment's generated
    capability map — the model PULLs that if it needs more, which
    is why this line stays short.

    Format v1.1. (Keep the generator and this block in step.)
    """
    t = cfg()["tiers"][tier_key]
    cap = t.get("capabilities", {})

    def mark(k: str) -> str:
        return "yes" if cap.get(k) else "NO"

    base = str(t.get("model", "")).rsplit("/", 1)[-1]
    if base.endswith(".gguf"):
        base = base[:-5]
    fb = " (FALLBACK - requested tier unavailable)" if is_fallback else ""
    why = f"| reason {reason} " if reason else ""
    return (
        f"[SENTRA-TIER {tier_key}{fb} "
        f"{why}"
        f"| model {base or 'unknown'} "
        f"| context {cap.get('context_tokens', 'unknown')} tokens "
        f"| tools={mark('tools')} vision={mark('vision')} coding={mark('coding')} "
        f"| detail the deployment capability map]"
    )


def _inject_capability_line(messages: list, tier_key: str, is_fallback: bool,
                            reason: str = "") -> list:
    """Prepend the tier line to the FIRST system message.

    MERGED into the existing system message rather than added as a second one: every
    provider we route to accepts a single leading system message and some are ambiguous
    about a second. If there is no system message, one is inserted at the front.
    Non-system messages are never reordered.

    SAFE FOR ROUTING: classify() and its helpers read conversation_messages() (non-system
    only), so this line can never change which tier is chosen. It only adds ~45 prompt
    tokens to the spend log's system_tokens.

    The line is deterministic per tier, so a provider's prompt-cache prefix stays stable
    within a tier. A fallback changes the line — which is correct, the context genuinely
    changed.
    """
    line = _capability_line(tier_key, is_fallback, reason)
    out = list(messages or [])
    for i, m in enumerate(out):
        if (isinstance(m, dict) and m.get("role") == "system"
                and isinstance(m.get("content"), str)):
            out[i] = {**m, "content": line + "\n\n" + m["content"]}
            return out
    return [{"role": "system", "content": line}] + out


def cached_tokens_from(usage: dict) -> int:
    """Cache-READ prompt tokens reported by the upstream. 0 = no hit reported.

    Added 2026-09-21 (mem_6836): the spend log billed EVERY prompt token at the full
    input price and never recorded cached tokens, so the cloud cache-hit rate was
    unmeasurable AND the cost figure was overstated whenever a cache hit occurred.
    OpenRouter normalises to usage.prompt_tokens_details.cached_tokens; DeepSeek's
    native field is prompt_cache_hit_tokens; Anthropic reports cache_read_input_tokens.
    """
    if not usage:
        return 0
    d = usage.get("prompt_tokens_details") or {}
    for v in (d.get("cached_tokens"),
              usage.get("prompt_cache_hit_tokens"),
              usage.get("cache_read_input_tokens")):
        if isinstance(v, (int, float)) and v > 0:
            return int(v)
    return 0


def tools_tokens(body: dict) -> int:
    """Size of the advertised TOOL SCHEMAS — the other large fixed overhead.

    The classifier excludes system messages and tool schemas from its thresholds, but
    nothing ever MEASURED them; the ~20k figure was an estimate. Logging the real
    number from live traffic answers it without needing OWUI's config API.
    """
    t = body.get("tools")
    if not t:
        return 0
    try:
        return est_tokens(json.dumps(t))
    except Exception:
        return 0


def system_tokens(body: dict) -> int:
    """Size of the system-message text (Sentra persona + memory-recall injection)."""
    total = 0
    for m in body.get("messages", []) or []:
        if m.get("role") != "system":
            continue
        c = m.get("content")
        if isinstance(c, str):
            total += est_tokens(c)
        elif isinstance(c, list):
            total += est_tokens(extract_message_text([m]))
    return total


def _content_len(content) -> int:
    """Byte length of a message's content, whatever shape it arrives in.

    Tool results arrive as a plain string, as a list of {"type": "text", "text": ...}
    parts, or (rarely) as something else entirely. Bytes, not characters, because the
    question being asked is "how much did this cost to carry", and the answer must
    not change because a log contained non-ASCII.
    """
    if content is None:
        return 0
    if isinstance(content, str):
        return len(content.encode("utf-8", "replace"))
    if isinstance(content, list):
        total = 0
        for item in content:
            if isinstance(item, str):
                total += len(item.encode("utf-8", "replace"))
            elif isinstance(item, dict):
                t = item.get("text")
                if isinstance(t, str):
                    total += len(t.encode("utf-8", "replace"))
        return total
    return len(str(content).encode("utf-8", "replace"))


def tool_result_stats(messages: list, top_n: int = 8) -> dict:
    """Measure the OBSERVATION CHANNEL: how much of the prompt is TOOL OUTPUT.

    Added 2026-09-24 (harness-lab Phase 0; SoL-Pi arXiv 2609.20519, mechanism 3
    "ObservationPack"). The spend log could already say how big a request was and how
    it split system / tools / conversation, but NOT how much of the conversation was
    tool OUTPUT — which is the only part of the prompt that mechanisms 2 and 3 act on.

    Why it matters in THIS stack: prompt_tokens are BIMODAL, p50 ~15.8k but p90
    ~253k (mem_6868). The median request has nothing to trim; the tail is long agent
    loops where tool results accumulate. Adopting a paper's 44.7% token reduction
    measured on someone else's workload, without this field, would be guessing.

    Bounded on purpose: the log is a JSONL file on a filesystem with ~6.7 GB free and
    this runs on EVERY request, so the per-tool map is capped at top_n entries
    (largest first) with the remainder folded into __other__.

    NOT used for routing. Nothing in classify() reads this: it is a measurement, and
    adding a routing input here would change behaviour on live traffic.
    """
    count = total = largest = 0
    by_tool: dict = {}
    for m in messages or []:
        if not isinstance(m, dict) or m.get("role") != "tool":
            continue
        b = _content_len(m.get("content"))
        if b <= 0:
            continue
        count += 1
        total += b
        if b > largest:
            largest = b
        name = m.get("name") or m.get("tool_name") or "unnamed"
        by_tool[name] = by_tool.get(name, 0) + b

    top = dict(sorted(by_tool.items(), key=lambda kv: -kv[1])[:top_n])
    if len(by_tool) > top_n:
        top["__other__"] = sum(v for k, v in by_tool.items() if k not in top)

    return {
        "tool_result_bytes": total,
        "tool_result_est_tokens": total // 4,   # same 4 chars/token basis as est_tokens()
        "tool_result_count": count,
        "tool_result_max": largest,
        "tool_result_by_tool": top,
    }


def compute_cost(usage: dict, tier: dict) -> float:
    """Cost in USD. Cached prompt tokens bill at the CACHE-READ price, not full input.

    price_cache_read_usd_per_mtok absent or null => unknown, so fall back to billing
    every prompt token at the full input price (conservative: never reports a saving
    it cannot justify).
    """
    pin = float(tier.get("price_in_usd_per_mtok", 0.0))
    pout = float(tier.get("price_out_usd_per_mtok", 0.0))
    pcache = tier.get("price_cache_read_usd_per_mtok")
    pt = int(usage.get("prompt_tokens", 0) or 0)
    ct = int(usage.get("completion_tokens", 0) or 0)
    cached = cached_tokens_from(usage)
    if pcache is not None and cached:
        cached = min(cached, pt)
        return round(((pt - cached) / 1_000_000.0) * pin
                     + (cached / 1_000_000.0) * float(pcache)
                     + (ct / 1_000_000.0) * pout, 8)
    return round((pt / 1_000_000.0) * pin + (ct / 1_000_000.0) * pout, 8)


# ---------------------------------------------------------------------------
# Classifier (SPEC decision 5 + local tools:true from mem_4168)
# ---------------------------------------------------------------------------

def classify(body: dict) -> tuple[str, str]:
    c = cfg()
    clf = c.get("classifier", {})
    msgs = body.get("messages", [])
    text = extract_message_text(msgs)
    tok = prompt_tokens(body)
    conv_tok = conversation_tokens(body)

    # 1. Privacy gate — security first, never leak secrets to cloud
    pg = c.get("privacy_gate", {})
    if pg.get("enabled", True) and find_secret(newest_user_text(msgs), pg.get("patterns", [])):
        return "local", "privacy_gate: secrets detected → local only"

    # 2. Image → vision tier (cheap = V4.1 Flash, the multimodal tier)
    if has_image(msgs):
        return "cheap", "image content → vision tier"

    # 3. Code → coding tier (conversation only — the system prompt contains
    # 'python'/'docker'/etc. and would otherwise force EVERY request to code)
    if is_code(conversation_messages(body), clf):
        return "code", "code detected → coding tier"

    # 4. Huge prompt → std (glm-5.3, 1M ctx)
    if tok > int(clf.get("large_prompt_token_limit", 150000)):
        return "std", "prompt >150K tokens → glm-5.3"

    # 5. OWUI internal task → local
    if is_internal_task(body, clf):
        return "local", "internal task (non-stream, small, JSON) → local"

    # 6. Short chat → local (tool-capable now, free)
    # Measured on CONVERSATION tokens (history + newest message), NOT total
    # prompt_tokens. System prompt + tool schemas are a ~constant ~20k overhead
    # that made this threshold unreachable against total tokens.
    if conv_tok <= int(clf.get("short_chat_token_limit", 4000)):
        return "local", "short chat (conv tokens) → local"

    # 7. Default → cheap (default + vision tier)
    return "cheap", "default → cheap"


# ---------------------------------------------------------------------------
# Sanitizer (local tier only; dormant now that local handles tools natively)
# ---------------------------------------------------------------------------

def sanitize_messages(messages: list, scfg: dict) -> list:
    out = []
    for m in messages:
        role = m.get("role")
        if role == "tool":
            txt = scfg.get("tool_role_text", "[Tool result] {content}").replace(
                "{content}", str(m.get("content", "")))
            out.append({"role": "user", "content": txt})
        elif role == "assistant" and m.get("tool_calls"):
            content = m.get("content") or ""
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                content += " " + scfg.get("tool_call_text", "[Tool call: {name}({args})]").replace(
                    "{name}", fn.get("name", "")).replace("{args}", str(fn.get("arguments", "")))
            out.append({"role": "assistant",
                        "content": content or scfg.get("null_content_replacement", "")})
        elif m.get("content") is None and not m.get("tool_calls"):
            out.append({"role": role, "content": scfg.get("null_content_replacement", "")})
        else:
            out.append(m)
    return out


def strip_local_only(messages: list, gate: dict) -> list:
    """Strip local-only recall content before a cloud-bound request.

    The memory filter injects a recall block (a system message) that may contain
    a section delimited by the local-only marker. That section must never reach
    a cloud provider. Replace it with a placeholder; the caller skips this for
    the local tier (no-op). Marker string must match
    memory_core.LOCAL_ONLY_SECTION_MARKER.
    """
    marker = gate.get("local_only_marker", "LOCAL-ONLY CONTEXT (do not send to cloud):")
    placeholder = gate.get("removed_placeholder", "[local-only context removed]")
    if not marker:
        return messages
    # The local-only section ends at the next known section header (or end of string).
    term = r"(?=\n(?:Source Policy:|User's Current Question:)|$)"
    pat = re.compile(re.escape(marker) + r".*?" + term, re.DOTALL)
    out = []
    stripped = 0
    for m in messages:
        content = m.get("content")
        if isinstance(content, str) and marker in content:
            cleaned = pat.sub(placeholder, content)
            if cleaned != content:
                stripped += 1
            out.append({**m, "content": cleaned})
        else:
            out.append(m)
    if stripped:
        print(f"[privacy-gate] stripped local-only content from {stripped} message(s) before cloud request", flush=True)
    return out


# ---------------------------------------------------------------------------
# SSE synthesis (local tier + fallback path)
# ---------------------------------------------------------------------------

def message_chunks(message: dict, model: str, finish_reason: str) -> list:
    """Build OpenAI-style SSE chunks from a full (non-stream) assistant message."""
    created = int(time.time())
    content = message.get("content") or ""
    tool_calls = message.get("tool_calls") or []

    first_delta: dict[str, Any] = {"role": "assistant"}
    if content:
        first_delta["content"] = content
    chunks = [{
        "id": "chatcmpl-router", "object": "chat.completion.chunk", "created": created,
        "model": model, "choices": [{"index": 0, "delta": first_delta, "finish_reason": None}],
    }]

    for i, tc in enumerate(tool_calls):
        fn = tc.get("function") or {}
        args = fn.get("arguments", "")
        if isinstance(args, dict):
            args = json.dumps(args)
        chunks.append({
            "id": "chatcmpl-router", "object": "chat.completion.chunk", "created": created,
            "model": model,
            "choices": [{"index": 0, "delta": {"tool_calls": [{
                "index": i, "id": tc.get("id", f"call_{i}"), "type": "function",
                "function": {"name": fn.get("name", ""), "arguments": args},
            }]}, "finish_reason": None}],
        })

    chunks.append({
        "id": "chatcmpl-router", "object": "chat.completion.chunk", "created": created,
        "model": model, "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}],
    })
    return chunks


def sse_stream(chunks: list, prefix: Optional[str] = None) -> AsyncIterator[bytes]:
    """Yield OpenAI-style SSE frames, optionally preceded by a raw prefix frame.

    `prefix` is the router's served-model status frame (see `_served_status_line`) and
    MUST already be a complete SSE frame — i.e. end in a blank line. Added 2026-11-02.
    """
    if prefix:
        yield prefix.encode()
    for ch in chunks:
        yield f"data: {json.dumps(ch)}\n\n".encode()
    yield b"data: [DONE]\n\n"


def extract_usage_from_sse_tail(tail: bytes) -> Optional[dict]:
    """Pull the last top-level 'usage' object from an SSE stream tail (OpenRouter include_usage)."""
    text = tail.decode("utf-8", "replace")
    best = None
    for line in text.split("\n"):
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            obj = json.loads(payload)
        except Exception:
            continue
        if obj.get("usage"):
            best = obj["usage"]
    return best


# ---------------------------------------------------------------------------
# Spend log
# ---------------------------------------------------------------------------

def write_spend(log_dir: str, entry: dict) -> None:
    try:
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "spend.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass  # logging must never break the response


# ---------------------------------------------------------------------------
# Spend summary — READ-ONLY reporting over spend.jsonl (added 2026-09-19)
# ---------------------------------------------------------------------------

def _norm_error(text: str) -> str:
    """Collapse the volatile parts of an upstream error so distinct CAUSES group together.

    Applied ONLY to the failure_reasons roll-up; the raw string stays in spend.jsonl untouched.
    Added 2026-11-02 — "135 failed" is not actionable, "132 x credit exhaustion" is.
    """
    s = re.sub(r"[0-9a-fA-F]{16,}", "<id>", str(text))
    s = re.sub(r"\d{3,}", "<n>", s)
    return s[:200]


def summarize_spend(log_dir: str, days: int = 7, now_ts: Optional[float] = None) -> dict:
    """Roll up spend.jsonl into per-tier requests, share, tokens, cost, latency.

    READ-ONLY: opens the log for reading only and never writes anything. A
    missing file and unparseable lines are tolerated (counted, never fatal) —
    a reporting endpoint must not be able to take the router down.

    days=0 means "all time". Timestamps are fixed-width UTC ISO ("%Y-%m-%dT%H:%M:%SZ"),
    so the window filter is a plain string compare — no date parsing, no timezone
    ambiguity, no dependency.
    """
    now = now_ts if now_ts is not None else time.time()
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - days * 86400)) if days else ""
    path = os.path.join(log_dir, "spend.jsonl")

    tiers: dict = {}
    routed: dict = {}
    reasons: dict = {}
    totals = {"requests": 0, "prompt_tokens": 0, "completion_tokens": 0,
              "cached_tokens": 0, "cost_usd": 0.0, "fallbacks": 0, "failed": 0}
    bad_lines = 0

    def bucket(key: str) -> dict:
        return tiers.setdefault(key or "unknown", {
            "requests": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "cached_tokens": 0, "cost_usd": 0.0, "latency_ms_sum": 0, "latency_n": 0,
            "fallbacks": 0, "failed": 0})

    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except Exception:
                    bad_lines += 1
                    continue
                ts = e.get("ts") or ""
                if cutoff and (not ts or ts < cutoff):
                    continue
                b = bucket(e.get("served_tier"))
                b["requests"] += 1
                totals["requests"] += 1
                for k in ("prompt_tokens", "completion_tokens", "cached_tokens"):
                    v = e.get(k) or 0
                    if isinstance(v, (int, float)):
                        b[k] += v
                        totals[k] += v
                cost = e.get("cost_usd") or 0.0
                if isinstance(cost, (int, float)):
                    b["cost_usd"] += cost
                    totals["cost_usd"] += cost
                lat = e.get("latency_ms")
                if isinstance(lat, (int, float)):
                    b["latency_ms_sum"] += lat
                    b["latency_n"] += 1
                if e.get("fallback"):
                    b["fallbacks"] += 1
                    totals["fallbacks"] += 1
                if e.get("status") != "ok":
                    b["failed"] += 1
                    totals["failed"] += 1
                    errs = e.get("errors") or []
                    if not errs:
                        reasons["<no errors recorded>"] = reasons.get("<no errors recorded>", 0) + 1
                    for err in errs:
                        k = _norm_error(err)
                        reasons[k] = reasons.get(k, 0) + 1
                rk = e.get("routed_tier") or "unknown"
                routed[rk] = routed.get(rk, 0) + 1

    n = totals["requests"]
    by_tier = []
    for k, b in sorted(tiers.items(), key=lambda kv: -kv[1]["requests"]):
        by_tier.append({
            "served_tier": k,
            "requests": b["requests"],
            "share_pct": round(100.0 * b["requests"] / n, 2) if n else 0.0,
            "prompt_tokens": b["prompt_tokens"],
            "completion_tokens": b["completion_tokens"],
            "cached_tokens": b["cached_tokens"],
            "cache_hit_pct": (round(100.0 * b["cached_tokens"] / b["prompt_tokens"], 1)
                              if b["prompt_tokens"] else None),
            "cost_usd": round(b["cost_usd"], 6),
            "avg_latency_ms": int(b["latency_ms_sum"] / b["latency_n"]) if b["latency_n"] else None,
            "fallbacks": b["fallbacks"],
            "failed": b["failed"],
        })
    totals["cost_usd"] = round(totals["cost_usd"], 6)
    totals["cache_hit_pct"] = (round(100.0 * totals["cached_tokens"] / totals["prompt_tokens"], 1)
                               if totals["prompt_tokens"] else None)
    return {
        "window_days": days,
        "since": cutoff or None,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "total_requests": n,
        "totals": totals,
        "by_served_tier": by_tier,
        "by_routed_tier": [{"routed_tier": k, "requests": v}
                           for k, v in sorted(routed.items(), key=lambda kv: -kv[1])],
        "failure_reasons": [{"reason": k, "count": v}
                            for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])[:10]],
        "unreadable_lines": bad_lines,
    }


# ---------------------------------------------------------------------------
# App + auth
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))
    if not ROUTER_API_KEY:
        print("WARNING: ROUTER_API_KEY unset — running in open dev mode.")
    yield
    await app.state.client.aclose()


app = FastAPI(lifespan=lifespan, title="Sentra Router v2")


def check_auth(request: Request) -> bool:
    if not ROUTER_API_KEY:
        return True
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip() == ROUTER_API_KEY
    return False


def _upstream_headers(tier: dict) -> dict:
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    key_env = tier.get("api_key_env")
    if key_env:
        key = os.environ.get(key_env, "")
        auth_type = tier.get("auth_type", "bearer")
        if auth_type == "bearer":
            h["Authorization"] = f"Bearer {key}"
        elif auth_type == "x-api-key":
            h["x-api-key"] = key
    return h


def _upstream_body(body: dict, tier: dict, stream: bool) -> dict:
    b = dict(body)
    b["model"] = tier["model"]
    b["stream"] = stream
    if tier.get("stream_usage") and stream:
        b.setdefault("stream_options", {"include_usage": True})
    # OpenRouter provider routing (e.g. steer away from a flaky upstream).
    # Configured per-tier in config.json as "provider_preferences".
    # Added 2026-09-13: ignore Together (mid-stream drops → "Upstream error
    # from Together: h2 protocol error"), still allow other provider fallbacks.
    if tier.get("provider_preferences"):
        b["provider"] = tier["provider_preferences"]
    return b


# ---------------------------------------------------------------------------
# Routing / fallback core
# ---------------------------------------------------------------------------

def _notice(routed: str, served: str) -> str:
    return f"[router: {routed} down → served by {tier_label(served, cfg()['tiers'][served])}]"


def _inject_notice(resp_json: dict, notice: str) -> dict:
    choices = resp_json.get("choices", [{}])
    if choices:
        msg = choices[0].setdefault("message", {})
        existing = msg.get("content") or ""
        msg["content"] = (notice + "\n\n" + existing) if existing else notice
    return resp_json


def _served_model_label(tier_key: str) -> str:
    return tier_label(tier_key, cfg()["tiers"][tier_key])


def _served_notice_text(requested: str, served_key: str) -> str:
    """The canonical one-line form: `[router: <requested> -> <served model>]`.

    A reply carrying NO such line did not come through the router — that is the whole
    point (maintainer, 2026-11-02: "the full one so i can see if its outside the autorouter").
    """
    return f"[router: {requested} \u2192 {_served_model_label(served_key)}]"


def _served_status_line(requested: str, served_key: str, mode: str) -> Optional[str]:
    """A complete SSE frame carrying an OWUI `status` event naming the served model.

    Added 2026-11-02. OWUI's middleware lifts a top-level `event` key out of ANY
    upstream SSE frame and re-emits it through its own event emitter
    (open-webui utils/middleware.py, streaming_chat_response_handler). That renders
    the text as the status line above the reply and persists it to the message's
    statusHistory — so the served model is visible WITHOUT putting anything into the
    message content: no chat-history pollution, nothing re-sent as context on later
    turns, nothing in exports.

    Returns None when disabled (mode != "status_event"). Streaming paths only — OWUI's
    NON-streaming handler has no event channel, so that path uses _served_text_tag().
    """
    if mode != "status_event":
        return None
    payload = {"event": {"type": "status", "data": {
        "description": _served_notice_text(requested, served_key),
        "done": True,
    }}}
    return "data: " + json.dumps(payload) + "\n\n"


def _served_text_tag(requested: str, served_key: str, mode: str) -> Optional[str]:
    """Plain-text prefix for the non-streaming return (no event channel there).

    Deliberately also used when mode == "status_event": a non-stream request gets the
    tag as content rather than nothing, since the status channel is unavailable there.
    """
    if mode not in ("status_event", "text_tag"):
        return None
    return _served_notice_text(requested, served_key)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "sentra-router-v2"}


@app.get("/spend/summary")
async def spend_summary(request: Request, days: int = 7):
    """READ-ONLY spend roll-up. Same Bearer auth as /v1/*; writes nothing.

    days=7 default; days=0 means all time.
    """
    if not check_auth(request):
        return JSONResponse(status_code=401, content={"error": {"message": "invalid or missing API key"}})
    try:
        days = max(0, min(int(days), 3650))
    except Exception:
        days = 7
    return JSONResponse(status_code=200, content=summarize_spend(
        cfg()["router"]["spend_log_dir"], days=days))


@app.get("/v1/models")
async def list_models(request: Request):
    if not check_auth(request):
        return JSONResponse(status_code=401, content={"error": {"message": "invalid or missing API key"}})
    data = [{
        "id": alias, "object": "model", "created": int(time.time()), "owned_by": "sentra-router",
    } for alias in cfg()["model_aliases"].keys()]
    return {"object": "list", "data": data}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    if not check_auth(request):
        return JSONResponse(status_code=401, content={"error": {"message": "invalid or missing API key"}})

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": {"message": "invalid JSON body"}})

    c = cfg()
    client: httpx.AsyncClient = request.app.state.client
    start = time.time()

    # 1. Privacy gate — always first, overrides forced tier + classifier (never leak to cloud)
    pg = c.get("privacy_gate", {})
    matched_pattern = pg.get("enabled", True) and find_secret(
        newest_user_text(body.get("messages", [])), pg.get("patterns", []))
    privacy = bool(matched_pattern)

    # 2. Forced-tier passthrough (sentra-local/cheap/std/code) OR classifier (sentra-auto)
    if privacy:
        routed_tier, reason = "local", "privacy_gate: secrets detected → local only"
    else:
        alias = c.get("model_aliases", {}).get(body.get("model", "sentra-auto"), {})
        route = alias.get("route", "auto")
        if route == "auto":
            routed_tier, reason = classify(body)
        else:
            routed_tier, reason = route, f"forced tier ({body.get('model')})"

    chain = [routed_tier] + list(c.get("fallback_chains", {}).get(routed_tier, []))
    if privacy:
        chain = ["local"]  # secrets detected: local only, NEVER cloud fallback

    want_stream = bool(body.get("stream", False))
    request_has_tools = has_tools(body)
    request_has_image = has_image(body.get("messages", []))
    # Served-model visibility (added 2026-11-02). config: router.served_model_notice
    #   "off"          -> today's behaviour (fallback notice only)
    #   "status_event" -> OWUI status line on streaming paths (non-polluting) +
    #                     plain-text tag on the non-stream path
    #   "text_tag"     -> plain-text tag on the non-stream path only
    served_notice_mode = c.get("router", {}).get("served_model_notice", "off")
    requested_model = body.get("model") or "sentra-auto"
    errors: list[str] = []
    served_tier: Optional[str] = None
    upstream_usage: Optional[dict] = None
    last_resp_json: Optional[dict] = None

    for i, tier_key in enumerate(chain):
        tier = c["tiers"][tier_key]
        is_fallback = i > 0

        # tools-attached guard: never serve a tool request from a non-tool tier
        if request_has_tools and not tier.get("capabilities", {}).get("tools", False):
            errors.append(f"{tier_key}: not tool-capable (skipped)")
            continue

        # vision guard (added 2026-11-02): never offer an IMAGE request to a tier that cannot see.
        # Without this an image routed to `cheap` (vision), on failure, falls back to `std` (NO
        # vision) and the upstream answers "No endpoints found that support image input" — a wasted
        # call and an unattributable failure. Seen 7x in the 2026-10-26..30 window.
        if request_has_image and not tier.get("capabilities", {}).get("vision", False):
            errors.append(f"{tier_key}: not vision-capable (skipped)")
            continue

        # sanitizer: only for tiers explicitly listed (dormant by default)
        up_msgs = body.get("messages", [])
        if tier_key in c.get("sanitizer", {}).get("tiers", []):
            up_msgs = sanitize_messages(up_msgs, c["sanitizer"])
        # privacy redaction: strip local-only recall before ANY cloud tier (local = no-op)
        if tier_key != "local" and c.get("memory_privacy_gate", {}).get("enabled", True):
            up_msgs = strip_local_only(up_msgs, c.get("memory_privacy_gate", {}))
        # Served-tier self-awareness (added 2026-11-04). Tells the MODEL which tier is
        # answering — the status line tells the human, never the model. Runs AFTER
        # sanitize/redaction so the line is never the thing that gets stripped.
        # Toggle: router.tier_self_awareness in config.json (absent = "on").
        if c.get("router", {}).get("tier_self_awareness", "on") != "off":
            up_msgs = _inject_capability_line(up_msgs, tier_key, is_fallback, reason)
        up_body = dict(body)
        up_body["messages"] = up_msgs

        # local tier + fallback paths: non-stream upstream -> synthesize SSE later
        non_stream_upstream = (tier_key == "local") or is_fallback
        headers = _upstream_headers(tier)

        try:
            if not non_stream_upstream and want_stream:
                # cloud first-attempt streaming: byte-passthrough
                req = client.build_request(
                    "POST", tier["base_url"] + "/chat/completions",
                    json=_upstream_body(up_body, tier, True), headers=headers)
                resp = await client.send(req, stream=True)
                if resp.status_code != 200:
                    err = (await resp.aread()).decode("utf-8", "replace")
                    errors.append(f"{tier_key}: HTTP {resp.status_code} {err[:200]}")
                    await resp.aclose()
                    continue
                served_tier = tier_key
                notice = _notice(routed_tier, tier_key) if is_fallback else None
                status_line = _served_status_line(requested_model, tier_key, served_notice_mode)

                stream_ctx: dict = {"usage": None}

                async def passthrough():
                    # Served-model status frame FIRST, before any upstream byte. OWUI
                    # lifts it out as an event (renders as the status line); it is never
                    # added to `tail`, so usage extraction is unaffected.
                    if status_line:
                        yield status_line.encode()
                    tail = b""
                    async for chunk in resp.aiter_bytes():
                        yield chunk
                        tail = (tail + chunk)[-16384:]
                    stream_ctx["usage"] = extract_usage_from_sse_tail(tail)
                    write_spend(c["router"]["spend_log_dir"], _spend_entry(
                        body, routed_tier, tier_key, stream_ctx["usage"], start, reason, is_fallback))

                return StreamingResponse(passthrough(), status_code=200, media_type="text/event-stream")

            else:
                # non-stream upstream (local, or fallback, or client didn't want stream)
                resp = await client.post(
                    tier["base_url"] + "/chat/completions",
                    json=_upstream_body(up_body, tier, False), headers=headers)
                if resp.status_code != 200:
                    errors.append(f"{tier_key}: HTTP {resp.status_code} {resp.text[:200]}")
                    continue
                resp_json = resp.json()
                served_tier = tier_key
                upstream_usage = resp_json.get("usage") or {}
                last_resp_json = resp_json
                break
        except httpx.TimeoutException:
            errors.append(f"{tier_key}: timeout")
        except httpx.ConnectError as e:
            errors.append(f"{tier_key}: connect failed ({e})")
        except Exception as e:
            errors.append(f"{tier_key}: {type(e).__name__}: {e}")

    # All tiers failed
    if served_tier is None:
        write_spend(c["router"]["spend_log_dir"], _spend_entry(
            body, routed_tier, None, None, start, reason, False, errors=errors))
        if privacy:
            return JSONResponse(status_code=403, content={"error": {
                "message": "router: secrets detected in prompt and local tier unavailable — "
                           "request denied to protect credentials (never sent to cloud). "
                           f"Matched pattern: {matched_pattern}",
                "type": "privacy_deny", "matched_pattern": matched_pattern,
                "errors": errors}})
        return JSONResponse(status_code=502, content={"error": {
            "message": f"router: all tiers failed (tried {chain}). Reasons: {errors}. "
                       "Check backend status / API keys.",
            "type": "router_total_failure", "chain_tried": chain,
            "errors": errors, "routing_reason": reason}})

    # Success path (non-stream upstream, or fallback notice injection)
    notice = _notice(routed_tier, served_tier) if served_tier != routed_tier else None
    if notice and last_resp_json is not None:
        last_resp_json = _inject_notice(last_resp_json, notice)

    # Served-model tag on the NON-STREAMING return only: the streaming paths carry the
    # status event instead (OWUI has no event channel on the non-stream path).
    if not want_stream and last_resp_json is not None:
        served_tag = _served_text_tag(requested_model, served_tier, served_notice_mode)
        if served_tag:
            last_resp_json = _inject_notice(last_resp_json, served_tag)

    write_spend(c["router"]["spend_log_dir"], _spend_entry(
        body, routed_tier, served_tier, upstream_usage, start, reason, served_tier != routed_tier))

    finish_reason = "stop"
    if last_resp_json is not None:
        choices = last_resp_json.get("choices", [{}])
        finish_reason = choices[0].get("finish_reason") or "stop"

    if want_stream:
        message = (last_resp_json or {}).get("choices", [{}])[0].get("message", {})
        model = c["tiers"][served_tier]["model"]
        return StreamingResponse(
            sse_stream(
                message_chunks(message, model, finish_reason),
                prefix=_served_status_line(requested_model, served_tier, served_notice_mode),
            ),
            status_code=200, media_type="text/event-stream")
    return JSONResponse(status_code=200, content=last_resp_json)


def _spend_entry(body, routed, served, usage, start, reason, fallback, errors=None) -> dict:
    """One spend-log line.

    Added 2026-09-21 (mem_6836) — the four fields that make the fixed overhead and the
    cache-hit rate MEASURABLE instead of estimated:
      system_tokens  — the persona + memory-recall injection
      tools_tokens   — the advertised tool schemas (the ~20k claim's other half)
      cached_tokens  — prompt tokens served from the provider's cache
      cache_hit_pct  — cached_tokens / prompt_tokens

    Added 2026-09-24 (harness-lab Phase 0, SoL-Pi mechanism 3): the tool_result_*
    fields, which measure the OBSERVATION CHANNEL — the part of the prompt mechanisms
    2 and 3 act on. Compare tool_result_est_tokens against prompt_tokens to get the
    share of a request that is tool output; compare tool_result_bytes across requests
    in one conversation to see whether the channel is COMPOUNDING (the tail behaviour)
    or flat (in which case there is nothing here to trim and the mechanism is a dud
    for this workload — that is a result, not a failure).
    """
    c = cfg()
    tier = c["tiers"].get(served) if served else None
    u = usage or {}
    pt = u.get("prompt_tokens")
    cached = cached_tokens_from(u)
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_model": body.get("model"),
        "routed_tier": routed,
        "served_tier": served,
        "upstream_model": tier.get("model") if tier else None,
        "routing_reason": reason,
        "fallback": fallback,
        "latency_ms": int((time.time() - start) * 1000),
        "prompt_tokens": pt,
        "conv_tokens": conversation_tokens(body),
        "system_tokens": system_tokens(body),
        "tools_tokens": tools_tokens(body),
        "cached_tokens": cached,
        "cache_hit_pct": (round(100.0 * cached / pt, 1)
                          if isinstance(pt, (int, float)) and pt else None),
        "completion_tokens": u.get("completion_tokens"),
        **tool_result_stats(body.get("messages", [])),
        "cost_usd": compute_cost(u, tier) if (tier and usage) else None,
        "status": "ok" if served else "failed",
        "errors": errors or [],
    }
    return entry
