# Sentra

A self-hosted household AI stack — memory, privacy tiering, model routing, and tools,
wired together by a protocol.

**Sentra** is one name for three things: the wake word, the conversational persona, and the
stack brand. The thin custom layer you build and own is called the **Sentra core**.

---

## Read this first — what this repo actually is

Sentra is **not** a single turnkey product. It is three layers, and only the first two are
shipped:

| Tier | What it is | Status |
|------|-----------|--------|
| **1 · Software** | Dockerized services: memory + knowledge, privacy gate, model router, MCP filesystem, exec sandbox | ✅ Shipped — works out of the box |
| **2 · Protocol** | Ralph Loop job-card template, system prompt, memory protocol, prompt library, to-do format | ✅ Shipped — config files, no code |
| **3 · Roadmap** | Orchestrator sidecar (autonomous loop runner, safety gates, audit diary, hard budget cap) | 🚧 Not built yet |

**The honest bottom line:** cloning this repo gives you **memory + privacy tiering +
routing + tools + a protocol + a prompt library**. It does *not* give you a fully
autonomous agent — the loop runner that executes Ralph jobs end-to-end is the roadmap item
(see `core/SPEC.md` §6).

---

## What's inside

```
sentra/
├── docker-compose.yml          # memory + router + MCP + exec (Tier 1)
├── docker-compose.llama.yml    # optional local-LLM tier (llama.cpp + GPU)
├── build.sh                    # one-command bring-up
├── init.sh                     # injects Filter + Tool + system prompt via the OWUI API
├── .env.example                # keys and admin account
│
├── core/                       # Tier 2 — the protocol layer
│   ├── SPEC.md                 # the system schema (canonical reference)
│   ├── system-prompt.md        # persona + memory protocol + guardrails + privacy tiers
│   ├── memory-protocol.md      # elaboration: store triggers, search strategy, layers
│   └── ralph-loop.md           # Ralph Loop v1.2 job-card template
│
├── memory-plugin/              # memory + knowledge system v5.2.1 (vendored, self-contained)
├── privacy-gate/               # local-only content is stripped before any cloud request
├── sentra-router/              # budget model router + redaction choke point (FastAPI)
├── mcp-exec/                   # server-side code-execution sandbox
├── mcp-filesystem/             # official MCP filesystem server (no custom code)
├── openwebui/                  # image build + post-rebuild restoration script
├── prompts/                    # prompt library: personas, workflows, task cards
├── todo/                       # to-do house format
│
└── addons/                     # optional, removable — the core never depends on one
    ├── sentra-face/            # talking-face avatar overlay (browser userscript)
    └── voice-satellite/        # voice satellites: car + pocket (reference template)
```

---

## The pieces, briefly

- **Memory + knowledge v5.2.1** — SQLite + a **local** embedding model, semantic gated
  recall, auto-store/auto-recall, source policies, privacy tiers, optional Obsidian sync.
  Runs as an Open WebUI Filter + Tool pair.
- **Privacy gate** — every stored item carries a tier. Content that is not `cloud_ok` is
  stripped before any cloud-bound request reaches a provider. Fails closed.
- **Sentra Router** — a thin, OpenAI-compatible FastAPI proxy that routes each request to
  the cheapest *capable* tier (local / cheap / standard / coding), logs real spend, and
  enforces both privacy mechanisms on the way out.
- **MCP filesystem** — the official `@modelcontextprotocol/server-filesystem`, no custom
  code.
- **MCP-exec sandbox** — server-side code execution (Python / JS / shell) with an
  allowlist, timeouts and rlimits.
- **Ralph Loop v1.2** — a job-card protocol for running projects safely:
  confirm → lock → loop → gates → VERIFIED exit.
- **Prompt library** — personas, workflows and task cards, with an explicit authority
  model so you always know which copy wins.

---

## Quick start (cloud-only)

```bash
git clone https://github.com/tscott6767/sentra && cd sentra
cp .env.example .env
./build.sh
# → Sentra is up: http://localhost:3000
```

Cloud-only needs just an OpenRouter key (or any OpenAI-compatible provider — see
`sentra-router/PROVIDERS.md`). A local LLM tier (llama.cpp + GPU) is opt-in via `.env` and
the compose override — see `docs/local-llm.md`.

Then finish the **Post-install setup** below.

---

## Post-install setup (first run, ~10 min)

`build.sh` brings up the stack, but a few steps are manual. Do them once, in your browser.

### 1. Open the web UI

```bash
hostname -I        # inside the container — get its IP
```

Browse to `http://<IP>:3000` from any device on your network.

### 2. Create the admin account

The first user you create becomes admin — there is no pre-set login. Just sign up.

### 3. Set your keys

```bash
openssl rand -hex 24          # → use as ROUTER_API_KEY
nano .env                     # set ROUTER_API_KEY + your provider key
docker compose up -d          # restart to apply
```

### 4. Add the memory plugin (Filter + Tool)

The Filter and the Tool live in **different places** in the Open WebUI UI:

| What | Paste this file | Into |
|------|-----------------|------|
| Memory Filter | `memory-plugin/memory_filter.py` | Admin → Functions → New Filter |
| Memory Tool | `memory-plugin/memory_tool.py` | Workspace → Tools → New Tool |

```bash
cat memory-plugin/memory_filter.py   # copy → paste into Admin → Functions
cat memory-plugin/memory_tool.py     # copy → paste into Workspace → Tools
```

Enable **Global** and activate on each.

### 5. System prompt

Paste `core/system-prompt.md` into **Admin → Settings → General → System Prompt**, after
replacing the `{{PLACEHOLDERS}}`. Note this is a **per-account** setting.

### 6. Connect the model router

**Admin → Settings → Connections → OpenAI API**:

- URL: `http://sentra-router:9100/v1`
- Key: your `ROUTER_API_KEY` from `.env`

Then add the model aliases: `sentra-auto`, `sentra-local`, `sentra-cheap`, `sentra-std`,
`sentra-code` (discover them from `GET /v1/models` on the router).

### 7. Add the MCP tool servers

**Admin → Settings → Tools → Tool Servers → Add**:

- MCP-Filesystem: `http://mcp-filesystem:8001`
- MCP-Exec: `http://mcp-exec:8004`

### 8. Attach the Memory Tool to your model

**Workspace → Models → edit your model → enable "Memory Tool v5"**.

> The hostnames `sentra-router`, `mcp-filesystem`, `mcp-exec` resolve only inside the
> Docker network (`sentra-net`) — that is why they work from Open WebUI without needing IPs.

---

## Privacy model

Two independent mechanisms protect data on the way out:

| Mechanism | Watches for | On match |
|---|---|---|
| `privacy_gate` (secret detection) | credential-shaped strings in the outgoing message | force the local tier; **deny** if local is down |
| `memory_privacy_gate` (tier enforcement) | recalled content tagged `local_only` / `household` | strip it before any cloud-bound request |

Both **fail closed**. The local embedding model never leaves the node — an embedding is a
semantic fingerprint of private content, so sending one to a cloud API would leak the
search itself. See `privacy-gate/` and `sentra-router/SECRET-REDACTION.md`.

---

## Add-ons

Add-ons are optional and removable. The core never depends on one.

| Add-on | What it is | Status |
|---|---|---|
| [`addons/sentra-face/`](addons/sentra-face/) | Talking-face avatar overlay — an audio-reactive avatar driven by the UI, installed as a browser userscript | ✅ Working |
| [`addons/voice-satellite/`](addons/voice-satellite/) | Voice satellites — a car unit and a pocket unit (wake → ASR → router → TTS) | 📄 Reference template |

The **voice satellites** are published as a reference implementation rather than a
turnkey product: the pipeline, the config surface and a minimal working endpoint are all
here, so you can wire in your own ASR, TTS and hardware. See its README.

---

## Design doctrine

**Adopt, don't build.** Agentic tooling moves too fast to hand-build. Sentra builds only
the core and adopts standard projects (Home Assistant, Frigate, Wyoming voice, Immich,
paperless-ngx, Vaultwarden, Jellyfin) as swappable parts over standard protocols (MCP,
MQTT/webhooks, OpenAI-compatible APIs).

**Swap rule:** a better project replaces the part, and the core is untouched.

See `core/SPEC.md` for the full schema, layer model and component status.

---

## Contributing & security

- `CONTRIBUTING.md` — house rules for changes.
- `SECURITY.md` — how to report a problem, and the project's stance on secrets.
- `docs/sanitisation.md` — what must never be committed (this repo is public, and the
  maintainer's rule is that no private address, hostname, key or personal detail ships).

---

## License

GPL-3.0 — see `LICENSE`.
