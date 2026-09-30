# Privacy Gate

Routing-aware privacy enforcement for the Sentra core: **local-only content must never
reach a cloud model tier.**

This is not a separate vault and not a second memory system. It is a small set of
coordinated changes across the three surfaces that already exist — the memory schema, the
recall block, and the router — so that the tier recorded with a memory is honoured at the
moment a request would leave your network.

Full design and locked decisions: **[`SPEC.md`](SPEC.md)**.

## The problem it solves

The leak is in the **routing** layer, not in storage.

1. The memory filter injects recalled memories into the request as a "contextual notes"
   block.
2. The router then decides whether that request goes to the local model or a cloud tier.
3. On a cloud tier, any local-only recalled content rides along and is exfiltrated.

Storing something privately is therefore not sufficient — the routing decision is what
actually decides whether it stays private.

## How it works

Three coordinated changes:

| # | Surface | Change |
|---|---|---|
| A | `memory_core.py` | Add a `privacy` column (`cloud_ok` / `local_only` / `household`) to the memory and knowledge tables. Store/search accept and return it. |
| B | `memory_filter.py` | The injected recall block carries per-snippet privacy, so the router can tell the two apart in the text it receives. |
| C | `sentra-router/app.py` | Before **any** cloud-tier request, strip non-`cloud_ok` snippets from the recall block and replace them with a one-line placeholder. On the local tier this is a no-op. |

Plus a standing guardrail: **embeddings stay local.** An embedding is a semantic
fingerprint of private content, so sending one to a cloud embedding API leaks the
search itself.

## Design notes worth knowing

- **Fail-closed.** Only `cloud_ok` reaches the cloud section. `local_only` *and*
  `household` are stripped. The safe default for a reserved value in a security gate.
- **Strip, don't redact.** Content-level redaction leaks meaning — research on implicit
  identity put the residual at roughly 95% for this kind of data, because household
  information is mostly implicit identity rather than clean, redactable tokens. The gate
  removes the snippet entirely and leaves a marker saying it did.
- **Ordering is solved by markers, not by reordering.** The filter injects recall
  *before* the router picks a tier, so the router always sees the already-injected array
  and can act on the markers it finds there.
- **Two similarly-named mechanisms coexist.** `privacy_gate` (secret-shape detection in
  the router config) and `memory_privacy_gate` / `tier_redaction` (this feature) are
  separate keys with separate jobs. They must not be conflated in code or docs.
- **Additive schema change only.** No destructive migration.

## Verification

The gate is only meaningful if it is tested in both directions. The exit criteria in
`SPEC.md` require, at minimum:

- a `local_only` memory is recalled, the request is cloud-bound → the content is **absent**
  from what leaves;
- the same memory with a local-bound request → the content is **present**;
- with no local-only content present, redaction is a **no-op** (zero regression on
  normal traffic).

Test with fixture data, not real secrets.
