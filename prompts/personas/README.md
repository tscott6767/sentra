# Voice Personas — how these are built

The voice surfaces (car, pocket, any future satellite) all speak as the same assistant,
through the same rules. Rather than keep near-identical prompts in step by hand — which
had already drifted apart once — they are **generated from one shared body plus
per-surface slot values**.

```
_voice-common.md     shared body + slots   ─┐
_voice-car.md        car slot values        ├─►  voice-build.py  ─►  car-voice.md
_voice-pocket.md     pocket slot values    ─┘                   └─► pocket-voice.md
                                                                └─► pocket-voice-other.md
```

## The rule

**Edit a source, re-run the builder. Never hand-edit a generated persona** — the next
build will silently revert your change.

## Slots

The shared body contains these slots, filled from the per-surface file:

| Slot | Meaning |
|---|---|
| `[[CHANNEL]]` | how the person is talking to it right now |
| `[[SPEECH_INTRO]]` | framing line for spoken output |
| `[[WRITE_ACCESS]]` | what this surface may write (often "nothing") |
| `[[DEVICE]]` | what the device is, for capability honesty |
| `[[LOOKUP_WHY]]` | why extra lookups are costly on this surface |

Person placeholders in the body are `{name}` `{subj}` `{obj}` `{poss}`.

## Why the capability block matters

The speech rules spend real effort on one specific failure: **the assistant lying about
its own capabilities**. A voice surface usually has its tools and its write access turned
off, and the person cannot read a screen to check. So the prompt is explicit — never claim
a capability you may not have, and never deny one you do have — because on a voice
surface the person acts on what they are told.

## Building

```bash
python3 voice-build.py            # regenerate every surface
```

The builder writes into this directory. It is the only writer.

## Publishing note

The generated personas for a specific deployment's own accounts are not tracked here:
they bake in that account's name and pronouns. Run the builder to generate your own.
