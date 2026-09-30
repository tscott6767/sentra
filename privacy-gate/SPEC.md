# SPEC — Sentra Privacy Gate

Routing-aware privacy gate on the existing memory system. **NOT** a separate vault.

The leak is in the ROUTING layer: memory-filter-injected recall reaches the router, and
when the router sends a request to a cloud tier, any local-only recalled content
exfiltrates to the upstream provider.

## Brief

Three coordinated changes across three code surfaces:

1. **PRIVACY TIER** on memories + knowledge (`memory_core.py` schema)
2. **MARKER EMISSION** in the recall block (`memory_filter.py`)
3. **REDACTION CHOKE POINT** in the router (`sentra-router/app.py`) — strip local-only
   content from cloud-bound requests, leave it intact for local.

Plus a standing guardrail: embeddings stay local.

## Locked decisions

1. **Privacy field values** — enum `local_only` / `household` / `cloud_ok`, added to
   BOTH the `memories` and `knowledge_items` tables (split-brain tiering would be a leak
   vector in disguise). New column, default `cloud_ok`.

2. **Default for existing rows** — `cloud_ok`. Local-first routing already sends most
   traffic to the local tier; only explicit exceptions get `local_only`. No back-fill.

3. **Marker format** — the recall block is split into two labelled subsections the router
   can match reliably:
   - `cloud_ok` snippets (unchanged)
   - `local_only` snippets (clearly delimited)

   Rejected: sentinel-token wrapping (`[[LOCAL_ONLY]]…`) — more fragile to parse.

4. **Redaction behaviour on cloud** — STRIP ENTIRELY, replace with a one-line
   `[local-only context removed]` placeholder. Partial redaction rejected: content-level
   redaction leaks meaning (a high residual semantic leak on implicit identity, and
   household data is mostly implicit identity, not redactable tokens).

5. **Config key naming** — distinct keys `memory_privacy_gate` / `tier_redaction` in the
   router config, to AVOID collision with the existing `privacy_gate` (secret-shape
   detection). They must coexist and not be confused in code or docs.

6. **`household` tier scope** — the enum is complete (3 values), but only `local_only` /
   `cloud_ok` have active code paths. `household` is reserved.
   **Grouping is FAIL-CLOSED** — only `cloud_ok` reaches the cloud section; both
   `local_only` AND `household` strip before cloud. This is the safe default for a
   reserved value in a security gate (fail closed, not open).

7. **Autonomy dial** — MEDIUM (confirm at phase changes + milestones). This is
   security-adjacent code: the choke-point logic gets reviewed before it ships.

## Architecture (three code surfaces)

### A. `memory_core.py` — schema + store/search plumbing
- Add a `privacy` column (TEXT, default `cloud_ok`) to `memories` and `knowledge_items`.
- `store_memory()` / `store_knowledge()` accept an optional `privacy` param.
- `search_memories()` / `search_knowledge()` return `privacy` in hit dicts.
- Schema migration is additive (`ALTER TABLE`) and non-destructive.

### B. `memory_filter.py` — marker emission
- `build_context_block()` (in `memory_core`) emits the recall block; the filter's
  `_inject_system()` inserts it. The block must carry per-snippet privacy so the router
  can distinguish `cloud_ok` from `local_only` content in the injected text.

### C. `sentra-router/app.py` — redaction choke point
- Before ANY cloud-tier request, scan the message array for the recall block and strip
  `local_only`-marked content, replacing it with `[local-only context removed]`.
- Local tier: leave intact (no-op).
- Marker-then-redact sidesteps the ordering problem: the filter injects recall BEFORE
  the router picks local vs cloud, so the router sees the already-injected array.

### D. Embeddings guardrail (policy + config)
- The local embedding model MUST stay local. It is a semantic fingerprint of private
  content; sending it to a cloud API leaks the search itself.

## Critical bucket rule (protects the Ralph Loop)

- Project state (SPEC.md, TODO.md, progress notes, code) = **CLOUD-OK** — a cloud coder
  must be able to read it.
- Personal data = **LOCAL-ONLY**.
- The two buckets must NOT overlap, or the Ralph Loop's "read state from memory + files"
  step breaks on cloud coding passes (the guard strips the loop's own state).

## Recommended workflow

- Build against DUMMY/FIXTURE data (never secret) or redacted real data.
- Final integration/debug pass switches to the LOCAL model to reason about real values.
- Redaction restoration is AUTOMATIC per-request (not a model-switch step).
- Expect value-dependent bugs to surface only in the final local pass.

## Hard constraints

- Must NOT break existing memory recall/storage.
- Must NOT break OWUI model selection.
- Additive schema change only — no destructive migration.
- Secrets only in `.env` — never read, printed or moved.
- Embeddings never leave the local node.
- The existing `privacy_gate` (secret detection) is untouched — this is a SEPARATE
  mechanism.

## Exit criteria (the work ends only when ALL are verified)

- [ ] `privacy` column exists on both tables; existing rows default `cloud_ok`; migration non-destructive
- [ ] `memory_store` / `knowledge_add` accept `privacy`; `memory_search` / `knowledge_search` return it
- [ ] Recall block carries per-snippet privacy markers (`cloud_ok` vs `local_only` distinguishable)
- [ ] Router strips `local_only` content on cloud-bound requests (verified with fixture data)
- [ ] Router leaves local-only content INTACT on the local tier (no-op verified)
- [ ] Redaction is a no-op when no local-only content is present (zero regression on normal traffic)
- [ ] Existing `privacy_gate` (secret detection) still works — no collision or confusion
- [ ] Embeddings-stay-local guardrail documented and config-enforced
- [ ] End-to-end: local_only memory recalled → cloud request → content absent; local request → content present
