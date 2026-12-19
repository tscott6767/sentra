"""
title: Memory Filter
author: household-ai
description: Auto-recall and auto-store for persistent memory — adds pattern-based tagging,
             technical content extraction, trivial-exchange filtering, and STT
             wordlist normalization (homophone/misspelling rewriting, e.g. Centra->Sentra).
             Safety net for models that don't proactively call memory_store.
version: 5.6.2
"""

# CHANGELOG — the version string above is the only machine-readable marker; keep it honest.
# It is the answer to "is the DEPLOYED Function current?", and until 2026-11-04 it lied:
# the body declared 5.2.0 while already carrying 5.2.x logic, which made the question
# unanswerable by inspection. Bump it on every change.
#   5.6.2  2026-12-07  RECALL GUARDS. The inlet no longer runs full auto-recall on an
#                      automation's OWN instruction text, and the text we EMBED is
#                      capped. This is the root cause of the ~96 s app-wide freeze that
#                      hit every 15 min on the reply-loop grid: the "query" was the
#                      automation's ~13,000-char prompt, embedded at FULL length THREE
#                      times per turn by bge-m3 on CPU, synchronously in OWUI's event
#                      loop. Measured 2026-12-07: Batches 1/1 [00:31] x3, embed_ms
#                      31269/32347, 99.4% of one core, /health deaf throughout.
#                      Kill switch SENTRA_RECALL_GUARD=0 — which RESTORES the freeze.
#                      Rider: (conv_id or "?") so a missing conversation id cannot
#                      raise inside the outlet's log line (it used conv_id[:8] raw).
#   5.6.1  2026-11-30  AUTOMATION OPENERS COMPLETED (+ dash-normalised match key).
#                      v5.4's opener list held only FOUR entries while ~20 automations
#                      existed. That gap was invisible because v5.5 skipped every
#                      non-stream reply anyway — the over-broad guard was accidentally
#                      covering for an incomplete list. v5.6 removed the blanket and so
#                      EXPOSED 10 automations. Added their
#                      openers, and normalise em/en dashes in _prompt_key() so a prefix
#                      can include the dash AND survive a dash/encoding change.
#   5.6.0  2026-11-30  ROUTER-TAG UNWRAP: remove the router's OWN leading [router: ...] tag from
#                      a reply BEFORE the v5.5 guard and before storing. On the non-stream path
#                      the router prepends that tag into the reply CONTENT, so the guard was
#                      skipping EVERY non-stream turn - nothing said through a voice satellite
#                      reached memory between 2026-11-04 and 2026-11-30. The web chat
#                      streams, so its replies carry the tag as a status event instead and were
#                      unaffected - which is why the outlet check stayed green throughout.
#   5.5.0  2026-11-04  TRANSIENT-MARKER GUARD: never auto-store a reply carrying a per-request
#                      router marker ([SENTRA-TIER / [router: ). Kill switch SENTRA_TRANSIENT_GUARD=0.
#   5.4.0  2026-11-02  AUTO-STORE GUARDS: automation-prompt + exact-repeat suppression.
#                      Kill switch SENTRA_AUTOSTORE_GUARD=0.
#                      STAGED THAT DAY AND NEVER PASTED — confirmed 2026-11-04: the live Function
#                      was still the pre-fix body (zero `Auto-store SKIPPED (v5.4)` log lines).
#                      So this single paste carries 5.4.0 AND 5.5.0 together.

import os
import sys
import re
import logging

logger = logging.getLogger("memory_filter")

# ───────────────────────── STT Wordlist Normalization ─────────────────────────
# Homophone/misspelling normalizer driven by a plain-text wordlist file.
# One "<wrong> -> <right>" pair per line, '#' comments. mtime-cached so edits
# apply on the next message without a restart. The runtime file lives next to
# memory_core.py in the OWUI data dir (set OWUI_WORDLIST_PATH to override).
_WORDLIST_PATH = os.environ.get(
    "OWUI_WORDLIST_PATH",
    os.path.join(os.environ.get("OWUI_DATA_PATH", "/app/backend/data"), "wordlist.txt"),
)

_wl = {"stat": None, "regex": None, "map": {}}


def _load_wordlist():
    """Load/reload the wordlist only when the file changes. Returns the regex."""
    try:
        st = os.stat(_WORDLIST_PATH)
    except OSError:
        return _wl["regex"]  # file missing -> keep last good rules (or None)
    if _wl["stat"] == (st.st_mtime_ns, st.st_size):
        return _wl["regex"]  # unchanged since last load
    pairs = []
    try:
        with open(_WORDLIST_PATH, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "->" not in line:
                    continue
                wrong, right = (p.strip() for p in line.split("->", 1))
                if wrong and right:
                    pairs.append((wrong.lower(), right))
    except OSError:
        return _wl["regex"]
    _wl["stat"] = (st.st_mtime_ns, st.st_size)
    _wl["map"] = dict(pairs)
    _wl["regex"] = (
        re.compile(
            r"\b(" + "|".join(re.escape(w) for w in _wl["map"]) + r")\b", re.IGNORECASE
        )
        if pairs
        else None
    )
    return _wl["regex"]


def _normalize_words(text: str) -> str:
    """Apply wordlist replacements to text, preserving case."""
    rx = _load_wordlist()
    if not rx:
        return text

    def _fix(m):
        right = _wl["map"][m.group(0).lower()]
        return right.capitalize() if m.group(0)[0].isupper() else right

    return rx.sub(_fix, text)


# ── Lazy import (same pattern as memory_tool.py) ──
_mc = None


def _ensure_core():
    global _mc
    if _mc is not None:
        return _mc
    _data_path = os.environ.get("OWUI_DATA_PATH", "/app/backend/data")
    if _data_path not in sys.path:
        sys.path.insert(0, _data_path)
    import memory_core

    _mc = memory_core
    return _mc


try:
    _ensure_core()
except Exception as _e:
    logger.warning(f"memory_core not yet available at import: {_e}")


# ───────────────────────── Pattern Detection ─────────────────────────
# Patterns detect storeable technical content in assistant responses.
# When matched, the exchange gets tagged and the embedding is enhanced
# with extracted technical lines for better future searchability.

STORE_PATTERNS = {
    "infrastructure": [
        r"(?:llama-server|systemctl|docker|cmake|apt|pip|npm|npx|git\s+(?:clone|pull|push))\s+\S+",
        r"(?:--model|-m)\s+/[^\s]+\.gguf",
        r"(?:--port|-p|--ctx-size|-ngl|-c|-t)\s+\d+",
        r"\./[^\s]+/bin/[^\s]+",
        r"(?:LXC|VM|Proxmox|container)\s+\d+",
        r"(?:pct\s+(?:enter|set|create|start|stop)|qm\s+(?:start|stop|create|set))",
    ],
    "path": [
        r"/(?:opt|etc|var|usr|home|root|app|projects|models|users|mnt|srv|backups)/[^\s\"']{3,}",
    ],
    "decision": [
        r"(?:switch(?:ing|ed)?\s+to|choosing|decided\s+to|going\s+with|migrat(?:ing|ed)\s+to)\s+",
        r"(?:removed|replaced|deprecated|decommissioned|switched\s+from|wiped\s+and\s+installed)\s+",
    ],
    "config": [
        r"(?:port|ip|address|password|key|token|api[_-]?key|base[_-]?url)\s*[:=]\s*\S+",
        r"\.(?:service|conf|yaml|yml|json|env|sh|py|gguf)\b",
        r"(?:systemctl|cron|crontab|EnvironmentFile|ExecStart)\b",
    ],
    "hardware": [
        r"(?:Xeon|RTX|GPU|VRAM|RAM|NVMe|SSD|CPU|motherboard|HBA|SATA|PCIe|ZFS|mergerfs)\b",
        r"\d+\s*GB\s*(?:VRAM|RAM|SSD|NVMe|total)?",
    ],
    "fix": [
        r"(?:fixed|resolved|solved|root\s+cause|the\s+problem\s+was|the\s+fix\s+was|the\s+error\s+was)\s+",
        r"(?:error|fail|crash|oom|OOM|CUDA\s+error|broken)\s+(?:was|is|due\s+to|caused\s+by)\s+",
    ],
}

# Lines containing these patterns are extracted for enhanced embedding
_TECH_LINE_PATTERNS = [
    r"/(?:opt|etc|var|usr|home|root|app|projects|models|users|mnt|srv)/",
    r"(?:llama-server|systemctl|docker|cmake|pct|qm)\s+",
    r"(?:--port|-p|--ctx-size|-ngl|-c|-t|--host)\s+\S+",
    r"\.(?:service|conf|sh|py|gguf)\b",
    r"(?:ip\s+addr|nvidia-smi|curl\s+http|ss\s+-)",
]

# Trivial responses that don't need storage
_TRIVIAL_RESPONSES = frozenset(
    {
        "ok",
        "okay",
        "sure",
        "yes",
        "no",
        "done",
        "thanks",
        "thank you",
        "got it",
        "understood",
        "will do",
        "sounds good",
        "makes sense",
        "agreed",
        "perfect",
        "great",
        "cool",
        "nice",
        "indeed",
        "you're welcome",
        "no problem",
        "no worries",
        "correct",
    }
)


def _detect_patterns(text: str) -> set:
    """Detect storeable content patterns in text. Returns set of tag strings."""
    tags = set()
    for tag_name, patterns in STORE_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                tags.add(tag_name)
                break
    return tags


def _extract_technical_lines(text: str, max_lines: int = 5) -> str:
    """Extract key technical lines from assistant response for enhanced embedding."""
    lines = text.split("\n")
    tech_lines = []
    for line in lines:
        line = line.strip()
        if not line or len(line) > 300:
            continue
        for pat in _TECH_LINE_PATTERNS:
            if re.search(pat, line, re.IGNORECASE):
                tech_lines.append(line)
                break
        if len(tech_lines) >= max_lines:
            break
    return "\n".join(tech_lines)


def _is_trivial(user_text: str, asst_text: str) -> bool:
    """Check if exchange is too trivial to store."""
    # Never skip if patterns detected
    if _detect_patterns(asst_text):
        return False
    # Skip very short responses
    if len(asst_text) < 30:
        return True
    # Skip pure acknowledgment responses
    stripped = asst_text.lower().strip().rstrip(".!?")
    if stripped in _TRIVIAL_RESPONSES:
        return True
    # Skip if it's just a greeting + short pleasantry
    if len(asst_text) < 80 and not re.search(r"[.?]", asst_text):
        return True
    return False


# ── v5.4 AUTO-STORE GUARDS (2026-11-02) ──────────────────────────────────────
# The auto-store path wrote one memory per exchange, including the automation's
# OWN instruction text as the "user" turn — the same wide prompt re-stored on
# every run (Model Archive Watch >=5 copies, Omarchy >=5, Hardware Watch >=5).
# Those records match every query about their own topic and outrank the narrow
# record holding the answer: 2026-11-02 memory-eval measured KIR R@1 0.60 -> 0.30.
# Evidence: the 2026-11-02 memory-ranking evaluation.
# Kill switch (no code change, no restart): SENTRA_AUTOSTORE_GUARD=0
AUTOSTORE_GUARD = os.environ.get("SENTRA_AUTOSTORE_GUARD", "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)

# An automation's instruction text, never a record of anything. Explicit list so
# that a user's own long pastes are never caught by a "looks like a prompt" guess.
# ADD A NEW OPENING LINE HERE when a new automation is created.
#
# ⚠️ COMPLETED 2026-11-30 (v5.6.1). This list had drifted: four openers, ~20 automations.
# The gap was INVISIBLE until v5.6 because the v5.5 guard was skipping every non-stream
# reply anyway — the over-broad guard was accidentally covering for an incomplete list.
# Removing that blanket exposed 10 automations whose prompts start with none of the
# original four ("You are an…", "You are starting…", "You are producing…", plus six
# that do not begin "You are" at all), so their exchanges would have been auto-stored
# again — the exact class of wide, self-similar record that took KIR R@1 0.60 -> 0.30 on
# 2026-11-02. Measured against every automation prompt in the reference deployment.
# Prefixes are matched against _prompt_key() (collapsed, lowercased, dashes normalised),
# so they include the dash where it is part of the sentence and still survive if the
# live prompt uses a different dash character.
AUTOMATION_PROMPT_OPENERS = (
    "you are sentra's ",
    "you are running the ",
    "you are performing ",
    "respond with exactly the following text",
    # ── added 2026-11-30: the 10 automations v5.6 exposed ──
    "you are starting a new daily food intake log for ",  # daily food intake
    "you are producing the daily hardware market intelligence brief",  # hardware brief
    "you are an entrepreneurship advisor focused on practical, low-effort",  # money ideas
    "brave cloak watch - weekly check",  # brave-cloak-watch
    "open-source voice satellite research run - echo hardware reflash niche",  # echo reflash
    "generate the strait of hormuz daily briefing",  # hormuz briefing
    "weekly model-price-tracker advisory",  # price-tracker advisory
    "weekly network + storage map sweep review (sentra)",  # network/storage sweep
    "x api canary - one read a day",  # x-api-canary
    "x curation feed - phase 1 cold start",  # x cold start
)
# A FALSE-POSITIVE guard, not a provenance test. "You are performing well, and
# I think you should keep going with this approach" is a real sentence a user could
# type; it must not be swallowed. 120 chars clears every automation prompt
# measured on 2026-11-02. Accepted trade: a sub-120-char automation prompt would
# still be stored.
AUTOMATION_PROMPT_MIN_CHARS = 120

# Exact-repeat window. The corpus grows ~50/day, so 1000 ids is ~3 weeks — well
# past the daily-run repeat interval for every automation that logs.
AUTOSTORE_DUP_SCAN = 1000
AUTOSTORE_DUP_PREFIX = 200


def _collapse(text: str) -> str:
    """Whitespace-collapsed text, so reflowed copies still compare equal."""
    return " ".join((text or "").split())


def _prompt_key(text: str) -> str:
    """Collapsed, lowercased, DASH-NORMALISED — the form the opener list matches.

    Added 2026-11-30 with the completed opener list. Em/en dashes are folded to a plain
    hyphen so an opener may include the dash where it is part of the sentence without the
    match breaking if the live prompt uses a different dash character (they are easy to
    transpose and invisible in review).
    """
    return _collapse(text).lower().replace("\u2014", "-").replace("\u2013", "-")


def _is_automation_prompt(user_text: str) -> bool:
    """True when the 'user' turn is an automation's own instruction text."""
    t = _prompt_key(user_text)
    if len(t) < AUTOMATION_PROMPT_MIN_CHARS:
        return False
    return any(t.startswith(o) for o in AUTOMATION_PROMPT_OPENERS)


def _already_stored(user_id: str, user_text: str) -> bool:
    """True when this user already has a memory beginning with the same text.

    Fails OPEN: if the check itself errors, the exchange is stored as before.
    """
    prefix = _collapse(user_text)[:AUTOSTORE_DUP_PREFIX]
    if not prefix:
        return False
    try:
        mc = _ensure_core()
        with mc.db_connect() as conn:
            rows = conn.execute(
                "SELECT substr(user_msg, 1, ?) FROM memories "
                "WHERE user_id=? AND deleted_at IS NULL ORDER BY id DESC LIMIT ?",
                (AUTOSTORE_DUP_PREFIX * 3, user_id, AUTOSTORE_DUP_SCAN),
            ).fetchall()
    except Exception as e:
        logger.warning(f"autostore dup check failed, storing anyway: {e}")
        return False
    for row in rows:
        stored = row[0] if row else ""
        if _collapse(stored)[:AUTOSTORE_DUP_PREFIX] == prefix:
            return True
    return False


# ── v5.5 TRANSIENT-MARKER GUARD (2026-11-04) ────────────────────────────────
# The router injects a PER-REQUEST identity line into the model's context:
#   [SENTRA-TIER <tier> | reason <why> | model <name> | tools=.. vision=.. coding=..]
# and, on the non-stream path, prepends a human notice into the reply CONTENT:
#   [router: <requested> -> <served model>]
#
# Both are facts about ONE request. A memory is not. Storing one turns "the tier that
# answered this request" into "I am the local tier" — a durable identity claim that a
# DIFFERENT model reads back later, in a different conversation, as though it were
# always true. Observed 2026-11-04: the four tier acceptance-test chats
# referenced each other ("you've now asked this of all three conversational tiers"),
# and one tier had to publish a correction to a prior session.
#
# The marker is not the poison — it is the LABEL. We skip labelled exchanges because a
# labelled reply is BY CONSTRUCTION a report of which tier served one request, which is
# exactly what must not become durable. Do NOT "fix" this by STRIPPING the marker
# instead of skipping: stripping removes the fingerprint and leaves the claim.
#
# Known limitation, accepted: a model that describes its own tier WITHOUT echoing the
# marker is not caught. This is a proxy, not a proof.
# Kill switch, same shape as the v5.4 guard: SENTRA_TRANSIENT_GUARD=0
TRANSIENT_GUARD = os.environ.get("SENTRA_TRANSIENT_GUARD", "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)
TRANSIENT_MARKERS = ("[SENTRA-TIER", "[router: ")


def _carries_transient_marker(asst_text: str) -> bool:
    """True when the assistant's reply carries a per-request router marker.

    ANCHORED TO THE FIRST LINE (2026-11-10). The router prepends its notice at the
    START of the reply, so a reply that merely mentions the markers further down is
    not a per-request identity report and must not be skipped. Before this anchor,
    any conversation that discussed the tier line or this guard stored nothing.
    """
    first = (asst_text or "").lstrip().split("\n", 1)[0]
    return any(m in first for m in TRANSIENT_MARKERS)


# ── v5.6 ROUTER-TAG UNWRAP (2026-11-30) ─────────────────────────────────────
# The v5.5 guard above tests the FIRST LINE. That is right for [SENTRA-TIER (the model
# echoing its own context) but WRONG for [router: ...] on the NON-STREAM path: there the
# router ITSELF prepends
#   [router: <requested> -> <served>]
# into the reply CONTENT (sentra-router app.py, _served_text_tag + _inject_notice, because
# OWUI's non-stream handler has no status-event channel).
#
# So EVERY non-stream caller had EVERY reply skipped. Voice satellites and headless
# clients send stream:false, so nothing they said was
# written to memory at all between 2026-11-04 and 2026-11-30. The web chat STREAMS, so its
# replies carry the tag as a status event instead and were never affected - which is
# exactly why the outlet health check stayed green the whole time.
#
# So: UNWRAP the router's own wrapper first, then apply the guard to what remains. This is
# NOT the "strip the marker" mistake the v5.5 note warns against - that warning is about
# removing the MODEL's identity claim. The router's tag is added AFTER the model has
# spoken and the model never sees it, so it cannot be a claim. A reply that LEADS with
# [SENTRA-TIER is still skipped.
#
# LOOPS on purpose: a tool-using turn can carry TWO tags, because a client's tool loop
# re-sends and the router prepends again on each round. One strip is not enough.
ROUTER_TAG_RE = re.compile(r"^(?:\s*\[router: [^\]]*\]\s*)+")


def _unwrap_router_tags(text: str) -> str:
    """Remove the router's own leading [router: ...] tag line(s) from a reply."""
    return ROUTER_TAG_RE.sub("", text or "")


# ── v5.6.2 RECALL GUARDS (2026-12-07) ──────────────────────────────────────
# The inlet ran full auto-recall on EVERY turn, including automation runs, and
# embedded the query at FULL LENGTH. Both halves were expensive; neither was intended.
#
# WHY IT WAS A 100-SECOND FREEZE RATHER THAN A SLOW TURN. memory_core.embed() has no
# cap — MAX_EMBED_USER_CHARS is applied only when STORING — and the inlet embeds the
# query THREE times (search_memories, search_knowledge, expand_conversation_context).
# A web turn's query is a short question: ~0.6 s each, invisible. An automation turn's
# "query" is the automation's OWN instruction text, and one automation prompt was
# ~13,000 characters. bge-m3 (568M params, CPU, single-threaded encode) needs ~31 s for
# one of those, so one automation turn blocked OWUI's asyncio event loop for ~96 s —
# app-wide, /health included. Measured 2026-12-07: `Batches: 1/1 [00:31]`
# x3, embed_ms 31269 / 32347, 99.4% of one core, `inlet - Auto recall` 96 s after the
# automation was claimed.
#
# TWO INDEPENDENT GUARDS — either one alone removes the freeze:
#   1. an automation's instruction text is not a query — skip recall for it.
#      _is_automation_prompt() already existed and was already applied on the OUTLET
#      (auto-store); the INLET simply never asked. Applying it here is the semantic fix.
#   2. cap what we embed, so ANY oversized message is bounded. This is the SAFETY NET
#      for guard 1: an automation whose prompt is not in the opener list still gets
#      capped instead of embedded whole.
# Kill switch, same shape as the other guards: SENTRA_RECALL_GUARD=0
# (Disabling this restores the ~96 s freeze on every automation turn.)
RECALL_GUARD = os.environ.get("SENTRA_RECALL_GUARD", "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)

# 1000 chars is several times a long user question and well inside bge-m3's window,
# so a real query is never shortened in practice.
RECALL_QUERY_MAX_CHARS = 1000


def _clip_query(text: str) -> str:
    """Cap the text we EMBED.

    Local rather than memory_core.truncate_chars because that one appends
    " … [truncated]", and those tokens would end up inside the query vector.

    The trailing partial word is dropped ONLY when the last space is near the end of
    the window. Without that condition a message that is mostly ONE long unbroken
    token (a pasted blob, a giant URL) would collapse to almost nothing — the first
    cut of this helper returned 51 chars for a 12,952-char input, which is bounded
    but useless. Found by the self-test, not by reading it.
    """
    t = (text or "").strip()
    if len(t) <= RECALL_QUERY_MAX_CHARS:
        return t
    clipped = t[:RECALL_QUERY_MAX_CHARS]
    sp = clipped.rfind(" ")
    if sp >= int(RECALL_QUERY_MAX_CHARS * 0.9):
        clipped = clipped[:sp]
    return clipped


class Filter:
    def __init__(self):
        _ensure_core()

    def inlet(self, body: dict, __user__: dict = None):
        """Auto-recall: find relevant memories/knowledge and inject as context."""
        try:
            mc = _ensure_core()
            user_id = mc.get_user_id(__user__)
            if not user_id:
                return body

            messages = body.get("messages", [])
            if not messages or messages[-1].get("role") != "user":
                return body

            last_raw = messages[-1].get("content", "")
            last = mc.content_to_text(last_raw).strip()
            if not last:
                return body

            # STT wordlist normalization — rewrite homophones/misspellings
            # (e.g. Centra -> Sentra) so both recall and the model see canonical text.
            if isinstance(last_raw, str):
                norm = _normalize_words(last_raw)
                if norm != last_raw:
                    messages[-1]["content"] = norm
                    last = norm.strip()

            # Strip --private flag if present (prevents recall AND storage)
            query_text = re.sub(r"\s*--private\b", "", last).strip()
            if not query_text:
                return body

            # ── v5.6.2 RECALL GUARDS (2026-12-07) — see RECALL_GUARD above ──
            # Runs AFTER the STT normalisation above, so an automation prompt is still
            # canonicalised; it only skips the recall work.
            if RECALL_GUARD and _is_automation_prompt(query_text):
                logger.info(
                    "Auto recall SKIPPED (v5.6.2): automation prompt text, not a query"
                )
                return body
            query_text = _clip_query(query_text)

            conv_id = mc.get_conversation_id(body)

            # Auto-recall memories (exclude current conversation to avoid self-recall)
            mem_hits = mc.search_memories(
                query_text,
                user_id,
                mc.AUTO_RECALL_MIN_SIM,
                exclude_conversation_id=conv_id,
            )

            # Auto-recall knowledge
            know_hits = mc.search_knowledge(
                query_text, user_id, mc.KNOWLEDGE_AUTO_MIN_SIM
            )

            # Context expansion (find related conversation)
            conv_expansion = None
            if mem_hits:
                conv_memories = mc.expand_conversation_context(query_text, user_id)
                if conv_memories:
                    conv_expansion = mc.truncate_to_budget(
                        mc.format_conversation_expansion(conv_memories),
                        mc.CONTEXT_EXPAND_TOKENS,
                    )

            # Inject context if we found anything
            if mem_hits or know_hits or conv_expansion:
                src_txt = mc.format_source_policy_summary(user_id)
                block = mc.build_context_block(
                    query_text, mem_hits, know_hits, src_txt, conv_expansion
                )
                self._inject_system(messages, block)
                logger.info(
                    f"Auto recall: mem={len(mem_hits)} knowledge={len(know_hits)} "
                    f"conv_expand={bool(conv_expansion)} for {user_id}"
                )

        except Exception as e:
            logger.error(f"inlet error: {e}")
        return body

    def outlet(self, body: dict, __user__: dict = None):
        """Auto-store: save the conversation exchange as a memory, with pattern-based
        tagging and technical content extraction."""
        try:
            mc = _ensure_core()
            user_id = mc.get_user_id(__user__)
            if not user_id:
                return body

            if mc.is_muted(user_id):
                return body

            messages = body.get("messages", [])
            if len(messages) < 2:
                return body

            # Find the latest assistant message
            asst = next(
                (m for m in reversed(messages) if m.get("role") == "assistant"), None
            )
            if not asst:
                return body

            asst_text = mc.extract_assistant_text(asst)
            if not asst_text:
                return body

            # ── v5.6: unwrap the router's OWN wrapper BEFORE the guard ──
            # The guard below tests the FIRST LINE, and on the non-stream path the router
            # puts its own [router: ...] tag there. Without this, every non-stream
            # turn was skipped - see ROUTER_TAG_RE above. A tag-only reply (a tool-call
            # round) unwraps to empty and is dropped here, exactly as the guard dropped it.
            asst_text = _unwrap_router_tags(asst_text)
            if not asst_text:
                return body

            # ── v5.5: never store a per-request identity report ──
            # Runs FIRST: this reply is a report about one request, not a household fact,
            # and _is_trivial() would otherwise keep it (its paths match STORE_PATTERNS,
            # which is what makes these records unusually easy to recall later).
            # NOTE (v5.6): the router's own tag has already been unwrapped above, so what
            # this still catches is a reply that LEADS with [SENTRA-TIER - the model echoing
            # its own context - which is the case the guard was written for.
            if TRANSIENT_GUARD and _carries_transient_marker(asst_text):
                logger.info(
                    "Auto-store SKIPPED (v5.5): reply carries a per-request router marker"
                )
                return body

            # Find the corresponding user message
            user = next(
                (m for m in reversed(messages) if m.get("role") == "user"), None
            )
            if not user:
                return body

            user_text = mc.strip_recall_block(user.get("content", "")).strip()
            if not user_text:
                return body

            # STT wordlist normalization — store canonical spelling.
            user_text = _normalize_words(user_text)

            # Skip if --private flag
            if "--private" in user_text.lower():
                return body

            # Skip if this looks like a tool-call result or system prompt
            if user_text.startswith("Respond with exactly the following text"):
                return body

            # ── v5.4 auto-store guards (2026-11-02) ──
            if AUTOSTORE_GUARD:
                if _is_automation_prompt(user_text):
                    logger.info(
                        "Auto-store SKIPPED (v5.4): automation prompt text, not a record"
                    )
                    return body
                if _already_stored(user_id, user_text):
                    logger.info(
                        "Auto-store SKIPPED (v5.4): identical user text already stored"
                    )
                    return body

            # ── v5.1: Skip trivial exchanges ──
            if _is_trivial(user_text, asst_text):
                return body

            # ── v5.1: Pattern detection ──
            detected_tags = _detect_patterns(asst_text)

            # ── v5.1: Enhanced storage ──
            if detected_tags:
                # Extract key technical lines for better embedding
                tech_summary = _extract_technical_lines(asst_text)
                if tech_summary:
                    # Prepend technical summary to user_text so the embedding
                    # captures the technical content (store_memory embeds the
                    # first ~500 chars of user_text + ~350 chars of asst_text)
                    tag_label = ", ".join(sorted(detected_tags))
                    enhanced_user = (
                        f"{user_text}\n\n"
                        f"[Detected: {tag_label}]\n"
                        f"Key technical content:\n{tech_summary}"
                    )
                    tag_str = ", ".join(sorted(detected_tags))
                else:
                    enhanced_user = user_text
                    tag_str = ", ".join(sorted(detected_tags))
            else:
                enhanced_user = user_text
                tag_str = None

            conv_id = mc.get_conversation_id(body)
            mc.store_memory(user_id, conv_id, enhanced_user, asst_text, tags=tag_str)

            if detected_tags:
                logger.info(
                    f"Auto-store with tags [{tag_str}] for {user_id} "
                    f"(conv {(conv_id or '?')[:8]})"
                )
            else:
                logger.info(
                    f"Auto-store (no patterns) for {user_id} "
                    f"(conv {(conv_id or '?')[:8]})"
                )

        except Exception as e:
            logger.error(f"outlet error: {e}")
        return body

    @staticmethod
    def _inject_system(messages: list, block: str):
        """Insert a system message before the last user message."""
        sys_msg = {"role": "system", "content": block}
        messages.insert(len(messages) - 1, sys_msg)
