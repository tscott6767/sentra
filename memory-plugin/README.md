# Memory & Knowledge Plugin (v5.5.0)

The durable memory layer of the Sentra core. It gives a stock Open WebUI deployment
long-term, self-hosted memory: facts, decisions, infrastructure state and preferences
are stored, embedded locally, and recalled semantically on later turns.

Everything runs on your own hardware. The embedding model is local; nothing is sent
to a third-party embedding API.

## What lives here

| File | Role |
|------|------|
| `memory_core.py` | Shared core — SQLite schema, local `bge-m3` embeddings, search, storage, privacy tiers, optional Obsidian sync |
| `memory_filter.py` | Filter: inlet auto-recall + outlet auto-store (with pattern tagging) |
| `memory_tool.py` | Tool: model-callable memory / knowledge / source operations |
| `migrate_v5.py` | Schema check + function cleanup + core installation |
| `install.sh` | Standalone installer (for bare-metal / non-compose installs) |
| `wordlist.txt` | STT homophone normaliser data (see below) |

> **Version note.** The components version independently: `memory_filter.py` is **v5.5.0**, `memory_tool.py` is **v5.2.1**, `memory_core.py` is unversioned. The plugin as a whole is referred to as **v5.5.0**.

## How it's wired in this repo

1. `openwebui/Dockerfile` installs the plugin's runtime deps (`numpy`,
   `sentence-transformers`, `tiktoken`) into the Open WebUI image.
2. `docker-compose.yml` bind-mounts `memory_core.py` into the OWUI data dir.
3. `init.sh` injects the Filter + Tool functions and the system prompt via the OWUI API.

The Filter + Tool are Open WebUI **functions** — they are injected into the OWUI admin
panel, not run as standalone services. `init.sh` automates this; if the API has drifted,
it prints the manual steps instead.

## The five storage layers

The plugin provides two of the five layers the system prompt reasons about:

| Layer | Tools | Use for |
|---|---|---|
| Persistent Memory | `memory_store` / `memory_search` | facts, decisions, configs, infra state, preferences |
| Knowledge Items | `knowledge_add` / `knowledge_search` | reference material — a wiki, not a diary |

The other three (chat history, notes, knowledge bases) are built into Open WebUI. The
distinction matters: chat-history search indexes only a title and the first message, so it
is not a substitute for memory. See `core/memory-protocol.md`.

## Privacy tiers

Every stored item carries a `privacy` value, which decides whether it may leave your
network:

- `cloud_ok` *(default)* — may be sent to a cloud model tier.
- `local_only` — must never leave the local network.
- `household` — reserved; treated as fail-closed (stripped before cloud) until a
  household code path exists.

The recall block tags each snippet with its tier; the router's redaction choke point
(`../privacy-gate/`) strips everything that is not `cloud_ok` before a cloud-bound
request. Matching is fail-closed: only `cloud_ok` reaches the cloud.

## The wordlist (`wordlist.txt`)

A small, deliberately conservative normaliser that repairs speech-to-text homophones
(a microphone often hears the assistant's own name wrong). Format is one
`wrong -> canonical` pair per line; `#` comments and blanks are ignored.

**Read the caution at the top of the file before adding an entry.** This file silently
rewrites text in transit, so a pair that collides with a real word, name or place will
corrupt stored data irreversibly. Add only frequent, confirmed STT errors — never
hypotheticals — and comment every entry with a reason and a date.

## Deploying a changed wordlist

`wordlist.txt` here is the canonical source; the running copy is
`/app/backend/data/wordlist.txt` inside the Open WebUI container. Editing this file alone
does not change behaviour — push it in and the change applies on the next message (the
normaliser is mtime-cached, so no restart is needed).

## Notes

- The schema is versioned and migrations are additive (non-destructive). Check the
  current schema version in `memory_core.py` before upgrading.
- Embeddings stay local by design — an embedding is a semantic fingerprint of private
  content, so sending one to a cloud API would leak the search itself.
- The plugin is vendored here rather than cloned at build time, so a clone of this repo
  is self-contained.
