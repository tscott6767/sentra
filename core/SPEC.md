# Sentra — System Schema

**Version:** 1.1 · September 2026
**Status:** Doctrine and architecture LOCKED · software seats shipped · orchestrator sidecar on roadmap
**Scope:** Public, self-contained reference for the Sentra household AI stack. This is the canonical schema — every component, its type (software / protocol / roadmap / add-on), and its current state.

> **Changelog v1.0 → v1.1** — added the privacy gate (now shipped), the prompt library,
> memory v5.6.2 with privacy tiers, the `todo/` house format, and the add-on model
> (voice satellites, talking-face avatar). Component tables updated to match the repo.

---

## 1. Identity & Goal

- **System name / wake word:** Sentra — one name for the wake word, the conversational persona, and the stack brand.
- **The Sentra core** = the thin custom orchestration layer we build and own: memory system, Ralph Loop protocol, MCP glue, the privacy gate, and (on the roadmap) the orchestrator sidecar with safety gates, audit diary, and budget model-router.
- **Goal:** a long-term, open-source, self-hosted AI stack for family + SOHO use — controlled and grown by the maintainer, published as a public GitHub repo. In one phrase: **a domestic/SOHO Claude Code with broader options and usability.**
- **NOT the goal:** a globally top-ranked harness. Accepted honest ceiling: competitive with leading open-source harnesses on memory architecture, state-outside-chat, and local-first integration — not competing with frontier products on public benchmarks.
- **Dominant risk:** maintenance sustainability. Every decision must minimise long-term upkeep.

---

## 2. Doctrine — Adopt, Don't Build

Agentic tooling moves too fast to hand-build. We build only the **core** and adopt standard projects as **swappable parts** wired over standard protocols (MCP, MQTT/webhooks, OpenAI-compatible APIs). The core defines the contract; any project that speaks the protocol can fill a seat; a better project replaces a part without touching the core.

### We build & own — the Sentra core

| Component | Type | Status |
|---|---|---|
| Memory + knowledge system (v5.6.2: SQLite + local embeddings, semantic gated recall, privacy tiers) | software | ✅ Shipped (`memory-plugin/`) |
| Privacy gate (routing-aware: local-only content stripped before cloud-bound requests) | software | ✅ Shipped (`privacy-gate/`) |
| Ralph Loop protocol v1.2 (job cards: confirm → lock → loop → gates → VERIFIED exit) | protocol | ✅ Shipped (`core/ralph-loop.md`) |
| MCP glue: filesystem server + MCP-exec sandbox | software | ✅ Shipped (`mcp-filesystem/`, `mcp-exec/`) |
| System prompt (persona + memory protocol + guardrails + privacy tiers) | protocol | ✅ Shipped (`core/system-prompt.md`) |
| Prompt library (personas, task cards, workflows: the reusable prompt assets) | protocol | ✅ Shipped (`prompts/`) |
| Orchestrator sidecar: loop engine, safety gates, audit diary | software | 🚧 Roadmap |
| Hard cloud budget-cap enforcement (L6) | logic | 🚧 Roadmap (with sidecar) |

### We adopt & may swap — the parts

| Seat | Leading candidate |
|---|---|
| Chat UI + function host | Open WebUI |
| Execution engine (Ralph worker) | Hermes Agent (pilot; OpenClaw on watch list) |
| Home automation hub | Home Assistant (chosen over Domoticz — ecosystem size: voice, LLM integration, Frigate hooks, ESPHome) |
| CCTV + AI detection | Frigate |
| Voice satellites ("Sentra") | Wyoming protocol stack + HA; ESP32-S3 or Pi hardware; locally trained wake word |
| Photo library | Immich (or Nextcloud) |
| Paperwork OCR | paperless-ngx |
| Password vault | Vaultwarden |
| Media server | Jellyfin |
| Local compute | llama.cpp (multi-GPU) |
| Cloud fallback | OpenRouter, hard-capped monthly spend |

### Add-ons — optional, shipped alongside the core

Add-ons are self-contained and removable. The core never depends on one.

| Add-on | What it is | Status |
|---|---|---|
| `addons/sentra-face/` | Talking-face avatar overlay (browser userscript, audio-reactive rig) | ✅ Shipped |
| `addons/voice-satellite/` | Voice satellites — a car unit and a pocket unit (wake → ASR → router → TTS) | 📄 Reference template |

---

## 3. Layer Model

```
CHANNELS  Open WebUI web · chat bridges · Sentra voice satellites · notification targets
              \      |      /
       SENTRA CORE ORCHESTRATOR (sidecar — roadmap)
       Ralph protocol · gates · audit diary · L6 budget router
          |           |            |            |
   Memory v5.6.2   MCP tools    Home Assistant  Frigate CCTV
   + privacy gate  (sandbox)    (MQTT/webhooks) (events → HA)
          |
       ENGINES: local llama.cpp ⇄ OpenRouter (capped) ⇄ agentic engines
```

The **privacy gate** sits across the memory ↔ router boundary: recall injected into a
request is tier-tagged, and the router strips non-`cloud_ok` content before any
cloud-bound call.

---

## 4. Ralph vs engines — the critical design rule

Ralph is a **protocol** (a job card), not software. Engines are the **workers**. The engine works *under* Ralph, never instead of it:

1. The filled-in Ralph card becomes the standing instructions of the engine session.
2. Spec, progress notes, and code live on the shared filesystem.
3. Engine memory stays **disabled** — the memory plugin is the single source of truth.
4. Gates force a halt + ask the maintainer at: delete/overwrite · irreversible actions · same step failing twice · spec deviation.
5. Exit criteria must be **verified, not claimed** — machine output is evidence; engine confidence is not.

**Pilot (post-roadmap):** (a) Hermes-under-Ralph vs (b) plain local model + MCP tools in our own sidecar loop. Judge on: least custom glue · crash-resume behaviour · gate compliance · cost.

---

## 5. Capability domains → owners

| Domain | Owner |
|---|---|
| Memory, knowledge, context | Core (ours) |
| Privacy / data residency | Core — privacy gate (ours) |
| Research reports (L4) | Core glue (templates) + engines |
| Coding (L3) | Ralph + engine + MCP-exec sandbox |
| Autonomous jobs (L2) | Ralph + sidecar loop engine |
| Self-maintenance | Fleet health → gated remediation via sidecar |
| Voice interaction | Add-on voice satellites + core router |
| Home automation | Home Assistant (part) |
| CCTV | Frigate (part) |

---

## 6. Component status — shipped vs roadmap

### Shipped today (works out of the box)

| Component | Where it lives in this repo |
|---|---|
| Memory + knowledge v5.6.2 | `memory-plugin/` (Filter + Tool + core + installer) |
| Privacy gate | `privacy-gate/` (spec + router integration) |
| Sentra Router (budget model router + redaction choke point) | `sentra-router/` (FastAPI, Dockerfile) |
| MCP filesystem server | official `@modelcontextprotocol/server-filesystem` (no custom code) |
| MCP-exec sandbox | `mcp-exec/` (FastMCP server + Dockerfile) |
| Ralph Loop protocol v1.2 | `core/ralph-loop.md` |
| System prompt (persona + protocol + tiers) | `core/system-prompt.md` |
| Memory protocol elaboration | `core/memory-protocol.md` |
| Prompt library | `prompts/` |
| To-do house format | `todo/_TEMPLATE.md` |
| Add-on: talking face | `addons/sentra-face/` |
| Add-on: voice satellites (reference) | `addons/voice-satellite/` |

### Roadmap (not built — do not expect these in a clone)

| Component | Why it's not here yet |
|---|---|
| Orchestrator sidecar (loop engine) | Post-roadmap build — runs Ralph loops autonomously |
| Safety gates (L1) | Enforced by the sidecar; today enforced by the system prompt + human |
| Audit diary | Minimal version in scope; full version with the sidecar |
| Hard budget cap (L6) | Today: the router routes and logs spend; hard spend-cap enforcement is with the sidecar |

> **Honest framing:** a clone of this repo gives you **memory + privacy tiering + routing + tools + a protocol + a prompt library**, not a fully autonomous agent. The autonomous loop runner is the roadmap item.

---

## 7. Governance & maintenance

- **Swap rule:** a better project replaces the part; the core is untouched. Review seats ~quarterly.
- Thin glue only. Adopt upstream features instead of duplicating. Pin versions with a backup/rollback procedure.
- Document everything for hand-off — a non-original maintainer must be able to follow it.
- Update the roadmap on every decision or supersession.
- **Never commit secrets, private addresses, hostnames or personal data.** See `docs/sanitisation.md`.

---

## 8. References

- Ralph Loop template: `core/ralph-loop.md`
- System prompt: `core/system-prompt.md`
- Memory protocol: `core/memory-protocol.md`
- Privacy gate: `privacy-gate/SPEC.md`
- Router spec: `sentra-router/SPEC.md`
- Memory plugin: `memory-plugin/README.md`
- Prompt library: `prompts/README.md`
- Sanitisation policy: `docs/sanitisation.md`
