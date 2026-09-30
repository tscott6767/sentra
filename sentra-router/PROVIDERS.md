# Sentra Router v2 — Provider / Aggregator Reference

How to swap a tier to any OpenAI-compatible endpoint, plus a lookup list of aggregators/providers.

## How to swap (config-only, no code)

Edit these fields on a tier in `config.json`:

| Field | What it is | Example |
|---|---|---|
| `base_url` | provider's OpenAI-compatible base | `https://api.example.com/v1` |
| `model` | **their** model ID (not OpenRouter's slug) | `meta-llama/Llama-3.3-70B-Instruct` |
| `api_key_env` | env var name for the key | `EXAMPLE_API_KEY` |
| `auth_type` | `bearer` (default) or `x-api-key` | `bearer` |
| `stream_usage` | `true` if provider supports `stream_options.include_usage` (for spend log on streaming) | `true` |
| `price_in_usd_per_mtok` / `price_out_usd_per_mtok` | their per-M-token prices | `0.50` / `1.80` |
| `capabilities` | tools / vision / context_tokens / coding | `{ "tools": true, ... }` |

Then add the key to the router's `.env` and redeploy. `deploy.sh` → `probe.py` verifies the new tier live (reachable / tools / stream / vision) and fails loudly if it doesn't meet its declared capabilities.

## Aggregators (multi-provider, OpenAI-compatible)

| Provider | Base URL | Auth | Notes | Confidence |
|---|---|---|---|---|
| **OpenRouter** (current) | `https://openrouter.ai/api/v1` | Bearer | `vendor/model` slugs; dynamic spot pricing; `stream_usage` supported | High (in use) |
| **CheaperInference** | cheaperinference.com / platform.cheaperinference.com | Bearer (assume) | aggregates OpenAI + Anthropic + Google models; usage-based; drop-in (base URL + key only) | Med — confirm base URL from docs |
| **Together AI** | `https://api.together.xyz/v1` | Bearer | open models (`meta-llama/…`) | High |
| **Groq** | `https://api.groq.com/openai/v1` | Bearer | LPU, very fast open models | High |
| **Fireworks AI** | `https://api.fireworks.ai/inference/v1` | Bearer | serverless open models | High |
| **DeepInfra** | `https://api.deepinfra.com/v1/openai` | Bearer | open models (`org/model`) | High |
| **Mistral** | `https://api.mistral.ai/v1` | Bearer | Mistral models | High |
| **Cerebras** | `https://api.cerebras.ai/v1` | Bearer | very fast open models | Med-High |
| **DeepSeek** | `https://api.deepseek.com/v1` | Bearer | `deepseek-chat` / `deepseek-reasoner`; cheap | High |
| **Novita AI** | `https://api.novita.ai/v3/openai` | Bearer | open models | Med |
| **Hyperbolic** | `https://api.hyperbolic.xyz/v1` | Bearer | open models | Med |
| **Nebius AI Studio** | `https://api.studio.nebius.ai/v1` | Bearer | open models | Med |
| **Lambda** | `https://api.lambda.ai/v1` | Bearer | open models | Med |
| **Replicate** | `https://api.replicate.com/v1` | Bearer | `owner/model`; has OpenAI-compat endpoint | Med |

## Direct providers (OpenAI-compatible endpoints)

| Provider | Base URL | Auth | Notes | Confidence |
|---|---|---|---|---|
| **OpenAI** | `https://api.openai.com/v1` | Bearer | | High |
| **Anthropic** | `https://api.anthropic.com/v1` | **x-api-key** | `claude-*`; OpenAI-compat endpoint — use `auth_type: x-api-key` | Med |
| **Google Gemini** | `https://generativelanguage.googleapis.com/v1beta/openai` | Bearer | `gemini-*`; OpenAI-compat shim | Med |

## Notes

- **Base URLs and model IDs drift** — confirm from the provider's current docs at swap time. This list is a starting point; the deploy probe (`probe.py`) is the final arbiter: it tests the tier live and aborts on a declared-capability mismatch.
- **`auth_type: x-api-key`** exists specifically for providers like Anthropic that don't use `Authorization: Bearer`.
- **`stream_usage`** controls whether the router asks for `stream_options.include_usage` on streamed responses (so the spend log still captures token counts). Providers that reject that flag → set `false`; you lose token-level cost on streamed requests but nothing breaks.
