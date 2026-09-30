# Add-on: Voice Satellite

Push-to-talk voice access to Sentra from a device that is **not** a screen: a car, a
pocket-sized board, a phone.

> **This is a reference template, not a turnkey product.** The pipeline, the config
> surface, the per-device capability model and a minimal working endpoint are all here.
> You supply the ASR, the TTS and the hardware. See `../README.md`.

---

## Why a voice surface is different

A voice surface is a **narrow channel**, and most of the design work is in being honest
about how narrow:

- **Output is read aloud.** No markdown, no code, no URLs, no file paths, no identifiers.
  Short sentences, one idea each. If the value is something the person needs to *see*, the
  assistant says it will save it to a note instead of speaking it.
- **Latency is silence.** In a car, every extra lookup is another long pause while
  somebody waits. The prompt tells the assistant to answer from what it already knows and
  to use as few lookups as possible.
- **Capability honesty matters more here than anywhere else.** Tools are often off; write
  access is usually none. The person cannot read a screen to check what the assistant
  just claimed. So the prompt is explicit: never claim a capability you may not have, and
  never deny one you do have — because the person acts on what they are told.
- **Self-modification is refused.** The device cannot rewrite its own prompt or settings,
  and says so plainly if asked.

Those rules live in the prompt library — see `../../prompts/personas/`. The shared body
(`_voice-common.md`) plus a per-surface slot file generates each device's persona.

---

## Architecture

```
   ┌─────────────┐   1. press-to-talk     ┌──────────────────┐
   │  device     │ ─────────────────────► │  voice endpoint  │
   │ (car/pocket)│      audio in          │  (this add-on)   │
   └─────────────┘                        │                  │
          ▲                               │  2. ASR  ──► text│
          │                               │  3. POST /v1/chat│──► sentra-router ──► model tier
          │      5. audio out             │     /completions │
          └───────────────────────────────│  4. TTS  ◄── text│
                                          └──────────────────┘
```

The endpoint is deliberately thin: it converts speech to text, calls the **router** (so the
voice surface gets the same tiering and the same privacy gates as every other channel),
and converts the reply back to speech.

Route through the router, not straight to a provider. Going direct bypasses the privacy
gate — which is exactly the channel where a misdirected private detail is least visible.

---

## What is in this directory

| File | Purpose |
|---|---|
| `voice-endpoint.example.py` | A minimal, working reference endpoint: auth, rate limiting, ASR hook, router call, TTS hook. |
| `config.example.json` | The full config surface, with placeholders. Copy to `config.json`. |
| `README.md` | This file. |

`voice-endpoint.example.py` is runnable and deliberately small. Its ASR and TTS functions
are stubs with a documented interface — swap in whatever you use. It is a reference, not a
product: it favours being readable over being clever.

---

## Security — read this before exposing it

A voice endpoint is a **remote execution surface with a microphone**. Treated casually it
is the softest target in the stack.

- **It can act on your system.** The reference endpoint can read files and append to your
  to-do inbox. Anything with that capability needs real authentication.
- **Every accepted request costs money.** A full request is ASR + a model call + TTS. An
  unauthenticated endpoint is somebody else's free inference bill.
- **Never expose it directly.** If you must reach it beyond your LAN, put a VPN or an
  authenticated tunnel in front, add rate limiting, and then re-read this list.

The reference endpoint implements a bearer token and a simple rate limiter, because those
are the two gates that must exist *before* it is reachable from anywhere but localhost.
Neither is a substitute for keeping it on a private network.

---

## Adapting it

1. Copy `config.example.json` to `config.json` and fill in your values.
2. Replace `transcribe()` with your ASR. Return a string.
3. Replace `synthesise()` with your TTS. Return audio bytes.
4. Point `router.url` at your `sentra-router` instance, and give it your `ROUTER_API_KEY`.
5. Generate this surface's persona with `../../prompts/personas/voice-build.py`, and point
   `surface.persona_path` at it.
6. Decide the capability rules for this device (`tools_enabled`, `write_access`) and keep
   them consistent with the persona's slot file — the endpoint passes them through, and the
   prompt is what makes the assistant honest about them.

Install the Python dependencies the reference needs:

```bash
pip install flask requests
VOICE_ENDPOINT_TOKEN=$(openssl rand -hex 32) python3 voice-endpoint.example.py
```

## Hardware notes

The reference implementation is hardware-agnostic: anything that can record audio, make an
HTTP request and play audio back will work. A typical build is a small ESP32-class board
for the pocket unit and a single-board computer for the car, both over a local network.
Nothing here depends on that choice.
