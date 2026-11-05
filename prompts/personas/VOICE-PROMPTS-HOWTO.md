# Voice prompts — how they work, how to change them

**Applies to the voice surfaces** — a device that speaks a prompt assembled from a shared
body plus a per-surface slot file (for example a car agent and a pocket/mobile endpoint).

---

## 1 · The one rule

**Edit a SOURCE file. Never edit a GENERATED file.**

| | File | Who writes it |
|---|---|---|
| SOURCE | `_voice-common.md` | you |
| SOURCE | `_voice-car.md` | you |
| SOURCE | `_voice-pocket.md` | you |
| GENERATED | `car-voice.md` | `voice-build.py` — the car surface reads this |
| GENERATED | `pocket-voice.md` | `voice-build.py` — pocket, default profile |
| GENERATED | `pocket-voice-other.md` | `voice-build.py` — pocket, any other account |
| TOOL | `voice-build.py` | the assembler (the only writer) |

A generated file's header says so in capitals. Hand-edits to it are lost the next time the
builder runs.

## 2 · How the assembly works

`_voice-common.md` is the shared body: identity, speech rules, capabilities, guardrails,
tone. It contains five **slots** — `[[CHANNEL]]`, `[[SPEECH_INTRO]]`, `[[WRITE_ACCESS]]`,
`[[DEVICE]]`, `[[LOOKUP_WHY]]` — which each surface file fills in. Three of them sit *inline*
in a sentence, which is why the builder scans for `[[NAME]]` anywhere rather than by line.

`_voice-car.md` and `_voice-pocket.md` provide those slots, each as a block:

```
[[CHANNEL]]
Right now you are speaking to {name} through the speaker in {poss} car. ...
[[SPEECH_INTRO]]
{subj} cannot read a screen. ...
```

`{name}` `{subj}` `{obj}` `{poss}` are **person** placeholders:

- single-user surfaces substitute them **at build time**;
- a multi-user surface leaves them **intact**, and the endpoint substitutes the right
  account's pronouns at runtime.

## 3 · To change a prompt

1. Edit `_voice-common.md` (shared wording) or `_voice-car.md` / `_voice-pocket.md`
   (that surface only).
2. Build:
   ```sh
   python3 voice-build.py
   ```
3. A surface that reads the generated file live, every turn, needs **no restart**.

### Preview before you commit to it

```sh
# the words that change, ignoring line wrapping:
python3 voice-build.py --diff .
# or write to a staging dir and read it yourself:
python3 voice-build.py --out /tmp/staged
```

### Check for drift

```sh
python3 voice-build.py --check
```
Non-zero exit means a generated file no longer matches its sources — somebody hand-edited
it, or the builder was not re-run after a source edit.

## 4 · Deploying a prompt to a device

A device that cannot read your repo needs the generated file carried to it. Whatever the
transport, the contract is the same:

- deploy the **generated** file (never a source);
- **sha256-verify** after the copy, so a truncated transfer is caught;
- if the device keeps its prompt **embedded in code** as a fallback, you can ship a prompt
  change without a code change — the agent reads the file on each activation.

The separator contract: the file must contain **exactly one line that is exactly `===`**.
Everything above it is a human-readable header (status, version, changelog) and is stripped;
everything below is the prompt. Deploy tooling should refuse to install a file that breaks
this.

## 5 · Safety net

Keep the previous prompt **embedded in code** as a fallback. If the file is missing, empty,
or has lost its separator, the agent logs a warning and uses the embedded version. A bad
deploy cannot leave a device mute.

## 6 · A note on line wrapping

Separate source prompts often wrap the same sentences differently. The merged template
normalises wrapping, so a diff will show many line-break changes that carry **no meaning** —
the model never treats a line break as content. Use the `--diff` output (whitespace-
insensitive) to see only real wording changes.
