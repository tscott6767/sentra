# Add-ons

Optional, self-contained extensions. **The core never depends on one** — you can delete
any directory in here and everything in `core/`, `sentra-router/`, `memory-plugin/` and
`privacy-gate/` still works.

The bar for an add-on is deliberately lower than for the core. Add-ons are where
experiments live before they earn a seat.

## What ships here

| Add-on | What it is | Status |
|---|---|---|
| [`sentra-face/`](sentra-face/) | A talking-face avatar overlay — an audio-reactive rig driven by the assistant's own speech, installed as a browser userscript. | ✅ Working |
| [`voice-satellite/`](voice-satellite/) | Voice satellites — a car unit and a pocket unit. Wake → ASR → router → TTS, with per-device capability rules. | 📄 Reference template |

## Working add-on vs reference template

Be clear about which you are getting.

- **Working** (`sentra-face`) — the code runs as-is. You install it and it works.
- **Reference template** (`voice-satellite`) — the *design* and a minimal working endpoint
  are published so you can wire in your own ASR, TTS and hardware. It is not a turnkey
  binary, because a voice satellite is mostly an assembly of parts you already have
  opinions about.

A reference template is published deliberately rather than reluctantly: the honest version
of "here is how to build this" beats a half-working package.

## Publishing an add-on

1. Its own directory under `addons/`.
2. Its own README: what it is, what it needs, how to adapt it.
3. **Template config, never your working config** — see `../docs/sanitisation.md`.
4. State plainly whether it is working or a reference.
5. Add a row to the table above.
