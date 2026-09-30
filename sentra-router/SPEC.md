# SPEC — Sentra Router v2

A thin, self-hosted, OpenAI-compatible proxy that sits between your chat UI and your
model backends, and routes each request to the **cheapest capable tier**. It exists to cut
API spend without giving up capability, and to give one place where privacy rules are
enforced on the way out.

- **Type:** software (FastAPI + httpx + uvicorn)
- **Container:** `sentra-router`, host port `9100`
- **Contract:** real OpenAI-compatible endpoint on `/v1` — any client that speaks the
  OpenAI API can use it
- **State:** stateless apart from the spend log

## Design decisions

1. **Architecture.** FastAPI + httpx + uvicorn in its own container, on the same Docker
   network as Open WebUI. The UI connects to `http://sentra-router:9100/v1`.

2. **No LLM classifier.** Routing is heuristic — code fences, code keywords, prompt size,
   tool use, declared tier capabilities. Paying a model to decide which model to use is
   self-defeating at this scale, and it adds latency to every turn.

3. **Config is the single edit point.** `config.json` (path from `CONFIG_PATH`, default
   `/app/config.json`) holds every provider, model, price and capability. **Never edit
   code to swap a model or provider** — edit config, redeploy, probe.

4. **Provider-agnostic.** Any OpenAI-compatible endpoint works by setting `base_url`,
   `model`, `api_key_env`, `auth_type` (`bearer` | `x-api-key`) and `stream_usage`.
   See `PROVIDERS.md`.

5. **Streaming.** Cloud tiers are byte-passthrough SSE — the proxy **never** parses the
   stream and re-serialises it (an early version died doing exactly that). The local tier
   upstream is non-streaming, so the proxy synthesises a valid SSE stream for the client.

6. **Fallback chains.** `local → cheap → std`; `coding → cheap → std`; `std → an explicit
   honest error`. Timeouts default to 120s, retries 0 — fail fast down the chain rather
   than hang. A single-slot local backend that is busy fails fast to the next tier.

7. **Tools are first-class.** Tool-bearing requests must work end-to-end reliably, because
   coding and memory both depend on it. A router that only works half the time is worse
   than no router. Capability mismatches are declared in config and checked by the probe.

8. **Spend is logged.** Every request records tokens and computed cost, including cached
   tokens where the provider reports them, so routing decisions can be judged on real data
   rather than intuition.

9. **Auth.** A single bearer key (`ROUTER_API_KEY`) between the client and the router.
   Provider keys live only in `.env` and are referenced by name (`api_key_env`).

10. **Privacy on the way out.** Two independent mechanisms, deliberately separate:
    - `privacy_gate` — **secret-shape detection.** If the outgoing message looks like it
      contains a secret, the request is forced to the local tier; if the local tier is
      unavailable the request is denied rather than leaked. See `SECRET-REDACTION.md`.
    - `memory_privacy_gate` / `tier_redaction` — **memory tier enforcement.**
      `strip_local_only()` removes non-`cloud_ok` recalled content from any cloud-bound
      request. See `../privacy-gate/`.

## HTTP surface

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | liveness + readiness |
| `GET` | `/v1/models` | the model aliases this router exposes |
| `POST` | `/v1/chat/completions` | the main route — classify, pick a tier, proxy, fail over |
| `GET` | `/spend/summary` | spend + token aggregates (accepts a `days` window) |

## Model aliases

Clients address tiers by alias, so the UI config never changes when you swap a model
underneath:

| Alias | Route |
|---|---|
| `sentra-auto` | auto — the classifier decides |
| `sentra-local` | local tier only |
| `sentra-cheap` | cheap tier only |
| `sentra-std` | standard tier only |
| `sentra-code` | coding tier only |

## Config shape

```
router      host, port, api_key_env, timeout_seconds, retries,
            spend_log_dir, local_upstream_stream, fallback_notice
tiers       <name>: provider, base_url, model, api_key_env, auth_type,
            stream_usage, capabilities{tools,vision,coding,context_tokens},
            price_in/out/cache_read per Mtok, note
model_aliases  alias -> {route}
classifier  token thresholds, code-fence markers, code keywords
fallback_chains  tier -> [ordered fallbacks]
privacy_gate     secret patterns + on_match + local_down_action
memory_privacy_gate  enabled + local_only_marker
```

Tune thresholds in `classifier` without a redeploy. Prices are per million tokens and are
used only to compute the spend log — the router never invents a saving it cannot justify:
an unknown cache price is stored as `null` and falls back to full input price.

## Deployment

Secrets live only in `.env` on the router host. The deploy path is: stage config → deploy
→ run the probe → live test. `probe.py` is the final arbiter of a tier change: it tests
the tier live (reachable / tools / stream / vision) and aborts on a mismatch between the
declared and observed capabilities.

## Out of scope

- Hard monthly spend-cap enforcement — the router routes and logs; enforcement belongs
  with the orchestrator sidecar (roadmap).
- A model-based classifier.
- Any per-provider bespoke wire format beyond `bearer` / `x-api-key`.
