# Prompt Library

Every prompt in the stack, in one place, with an explicit authority model so it is always
clear **which copy wins** and **how a copy gets updated**.

## The three rules

These override convenience:

1. **One authoritative source.** At runtime, the live copy inside your chat UI is
   authoritative. Everything in this directory is *derived*, and carries its provenance
   (a `fetched-at` stamp and a hash) so drift is visible.
2. **One writer.** A single sync script is the only thing that writes derived copies. If
   it cannot fetch, it **fails loudly** — it never writes a partial set and never reports
   a silent success.
3. **No deletions.** Retire means *mark superseded*, not delete. Move means run a dry-run
   listing first. A changed derived copy is archived before it is overwritten.

The payoff: "which copy is authoritative?" and "has it drifted?" are answerable without
reading six directories.

## Layout

```
prompts/
├── _TEMPLATE.md          house format: header above ===, body below
├── personas/             system prompts for voice + chat surfaces
│   ├── _voice-common.md      shared body for every voice surface
│   ├── _voice-car.md         car surface slots
│   ├── _voice-pocket.md      pocket surface slots
│   ├── voice-build.py        the builder — the ONLY writer of generated personas
│   └── pocket-voice-other.md runtime-templated example output
├── workflows/
│   └── ralph-loop.md     pointer to the canonical Ralph Loop kickoff
└── tasks/
    └── pngtuber-avatar-orb.md   avatar rig art prompt (used by addons/sentra-face)
```

## Personas are generated, not hand-written

For voice surfaces, the prompts are **assembled**:

- `_voice-common.md` holds the shared body and the placeholder slots.
- `_voice-<surface>.md` holds that surface's slot values (`[[CHANNEL]]`,
  `[[SPEECH_INTRO]]`, `[[WRITE_ACCESS]]`, `[[DEVICE]]`, `[[LOOKUP_WHY]]`).
- `voice-build.py` is the single writer that emits the per-surface prompts.

**Edit a source, re-run the builder — never hand-edit a generated persona.** If you edit
the generated file directly, the next build silently reverts your change.

Person placeholders inside the body are `{name}` `{subj}` `{obj}` `{poss}` (name, subject
pronoun, object pronoun, possessive). A single-user surface can substitute them at build
time; a multi-user surface leaves them intact and substitutes per account at runtime.

> The generated personas for this project's *own* accounts are intentionally **not**
> published here — they are account-specific. Run the builder to generate yours.

## Adding a card

1. Copy `_TEMPLATE.md`.
2. Save it into the matching category directory.
3. Add a row to the index below.

## Index

| Card | Category | Purpose |
|---|---|---|
| `personas/_voice-common.md` | persona-source | shared body + slots for all voice surfaces |
| `personas/_voice-car.md` | persona-source | car surface slots |
| `personas/_voice-pocket.md` | persona-source | pocket surface slots |
| `personas/voice-build.py` | tooling | assembles the per-surface voice prompts |
| `personas/pocket-voice-other.md` | persona | example of a runtime-templated persona |
| `workflows/ralph-loop.md` | workflow | kickoff template for the Ralph Loop protocol |
| `tasks/pngtuber-avatar-orb.md` | task | art-generation prompt for the avatar rig |

## Maintaining a live prompt

1. Change it in the chat UI (authoritative).
2. Run the sync so the derived copy follows. **Never hand-edit a derived copy.**
3. If the change is structural, update this index in the same commit.
