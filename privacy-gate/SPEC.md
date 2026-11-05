# SPEC — Sentra Privacy Gate (LOCKED 2026-09-09, Ralph Loop v1.2 PHASE 1)

Routing-aware privacy gate on the existing memory system. NOT a separate vault.
The leak is in the ROUTING layer: memory-filter-injected recall reaches sentra-router,
and when the router sends a request to a cloud tier, any local-only recalled content
exfiltrates to OpenRouter/downstream providers.

## Brief
Three coordinated changes across three code surfaces:
1. PRIVACY TIER on memories + knowledge (memory_core.py schema)
2. MARKER EMISSION in the recall block (memory_filter.py)
3. REDACTION CHOKE POINT in sentra-router (app.py) — strip local-only content from
   cloud-bound requests, leave intact for local.
Plus a standing guardrail: embeddings (bge-m3) stay local.

## Locked decisions (PHASE 0 confirmed 2026-09-09)

1. **Privacy field values** — enum `local_only` / `household` / `cloud_ok`, added to
   BOTH `memories` and `knowledge_items` tables (split-brain tiering would be a leak
   vector in disguise). New column, default `cloud_ok`.

2. **Default for existing rows** — `cloud_ok`. Local-first discipline already routes
   most traffic to local anyway; only explicit exceptions get `local_only`. No
   back-fill (we have no data to tier 4,423 existing memories).

3. **Marker format** — the recall block (injected by `_inject_system` under
   `RECALL_BLOCK_MARKER = "Contextual Notes from previous discussion:"`) is split into
   TWO labeled subsections the router can regex out reliably:
   - `cloud_ok` snippets (unchanged)
   - `local_only` snippets (clearly delimited)
   Rejected: sentinel-token wrapping (`[[LOCAL_ONLY]]…`) — more fragile to parse.

4. **Redaction behaviour on cloud** — STRIP ENTIRELY, replace with a one-line
   `[local-only context removed]` placeholder. Partial redaction rejected (per Sept-8
   research: content-level redaction leaks meaning — ~95% semantic leak on implicit
   identity; household data is mostly implicit identity, not redactable tokens).

5. **Config key naming** — distinct key `memory_privacy_gate` / `tier_redaction` in
   sentra-router config.json, to AVOID collision with existing `privacy_gate`
   (secret-shape detection). They must coexist and not be confused in code or docs.

6. **`household` tier scope** — enum is complete (3 values), but only `local_only` /
   `cloud_ok` get active code paths THIS loop. `household` is reserved (0 household
   memories exist today). No household code path built yet.
   **Clarification (2026-09-09 build): grouping is FAIL-CLOSED — only `cloud_ok`
   reaches the cloud section; both `local_only` AND `household` strip before cloud.**
   This is the safe default for a reserved value in a security gate (fail closed,
   not open), and costs nothing since 0 household memories exist.

7. **Autonomy dial** — MEDIUM (confirm at phase changes + milestones). Security-adjacent
   code; the maintainer reviews the choke-point logic before it ships.

## Architecture (three code surfaces)

### A. memory_core.py — schema + store/search plumbing
- Add `privacy` column (TEXT, default `cloud_ok`) to `memories` and `knowledge_items`.
- `store_memory()` / `store_knowledge()` accept optional `privacy` param.
- `search_memories()` / `search_knowledge()` return `privacy` in hit dicts.
- `ALLOWED_KV_KEYS` gains `privacy`.
- Schema migration: SCHEMA_VERSION 4 → 5, additive ALTER TABLE (non-destructive).

### B. memory_filter.py — marker emission
- `build_context_block()` (in memory_core) emits the recall block; filter's
  `_inject_system()` inserts it. The block must carry per-snippet privacy so the
  router can distinguish cloud_ok vs local_only content in the injected text.

### C. sentra-router/app.py — redaction choke point
- Before ANY cloud-tier request, scan the message array for the recall block and
  strip `local_only`-marked content (replace with `[local-only context removed]`).
- Local tier: leave intact (no-op).
- Same pattern as the Sept-4 tool-history sanitizer (mem_4014), extended to memory.
- Marker-then-redact sidesteps the ordering problem: the filter injects recall BEFORE
  the router picks local vs cloud, so the router sees the already-injected array.

### D. Embeddings guardrail (policy + config)
- bge-m3 embedding MUST stay local (currently local CPU ✅). Pending GPU endpoint on
  The local tier stays local. Embeddings = semantic fingerprint of private content; sending
  them to a cloud API leaks the search itself.

## Critical bucket rule (protects Ralph Loop)
- Project state (SPEC.md, TODO.md, progress notes, code) = CLOUD-OK — cloud coder
  (qwen3-coder-next) must read it.
- Personal data = LOCAL-ONLY.
- The two buckets must NOT overlap, or Ralph Loop PHASE-2 "READ state from
  memory+files" breaks on cloud coding passes (guard strips the loop's own state).

## Coding workflow (decided Sept 8)
- Cloud phase builds against DUMMY/FIXTURE data (never secret) or redacted real data.
- Final integration/debug pass switches to LOCAL model to reason about real values.
- Redaction restoration is AUTOMATIC per-request (not a model-switch step).
- Expect value-dependent bugs to surface only in the final local pass.

## Hard constraints
- Must NOT break existing memory recall/storage (4,423 memories, 85 knowledge items live).
- Must NOT break OWUI model selection (v1 router's cardinal sin).
- Additive schema change only — no destructive migration.
- Secrets only in `.env` on the Open WebUI host — never read/printed/moved.
- No new LXC (temporary container freeze in effect).
- Embeddings never leave the local node.
- Existing `privacy_gate` (secret detection) untouched — this is a SEPARATE mechanism.

## Exit criteria (loop ends only when ALL verified)
- [ ] `privacy` column exists on both tables; existing rows default `cloud_ok`; migration non-destructive
- [ ] `memory_store` / `knowledge_add` accept `privacy`; `memory_search`/`knowledge_search` return it
- [ ] Recall block carries per-snippet privacy markers (cloud_ok vs local_only distinguishable)
- [ ] Router strips local_only content on cloud-bound requests (verified with fixture data)
- [ ] Router leaves local-only content INTACT on local tier (no-op verified)
- [ ] Redaction is a no-op when no local_only content present (zero regression on normal traffic)
- [ ] Existing `privacy_gate` (secret detection) still works — no collision/confusion
- [ ] Embeddings-stay-local guardrail documented + config-enforced
- [ ] End-to-end test: local_only memory recalled → cloud request → content absent; local request → content present

## Autonomy dial
**MEDIUM** (default). Variable rule: revisit at every milestone. Heavy confirmation
while the choke-point logic forms; freer once the loop is green.

## Out of scope (do not drift)
- Data-gap capture (address/health/vehicles/business/finances) — sequenced AFTER gate exists
- The local tier's availability fault (separate, tracked in the router TODO)
- `household` privacy tier active code path (reserved, not built this loop)
- Option C local rephrasing (implicit-identity transform) — deferred until A+B proven
- Apple-PCC-style TEE/attestation (research note only, not a build target)

## Re-entry triggers (Section 9)
Any drift a prod names → 15-min re-entry + SPEC re-lock. A crash/lost chat → READ
state from memory + files first, never assume.

## Related memory
mem_4437 (project decided) · mem_4591 (lockout fix — precondition) · mem_4014
(sanitizer pattern) · mem_4166 (router spec) · mem_3730 (memory v5.2)
