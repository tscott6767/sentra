# Memory Protocol & Storage Layers — canonical

**Authority:** canonical operational reference for the Sentra memory system.
**Referenced by:** the live system prompt, section *"Where the Detail Lives"*.
**Owner:** the maintainer applies, Sentra drafts. Versioned HERE, not in the prompt.
**Created:** 2026-09-21, as part of the v9 system-prompt refactor (stage 1).
**Why here:** this file sits beside the prompt it elaborates. It carries no
deployment-specific state — no addresses, hostnames or personal names — so it is safe to
publish and to keep under version control alongside the prompt.

---

## Status — read this before editing

**§ Memory Storage Protocol is a REFERENCE COPY. The live prompt is authoritative for the
behavioural rules; this file holds the rationale.**

That is the FINAL arrangement, not a pending one. v9 stage 2 — which would have moved the
behavioural rules into this file and left only triggers in the prompt — was **CANCELLED on
2026-09-21**. It measured at 1.3% of an average request (~$0.44/month): not worth converting an
always-in-context trigger into a retrieval-dependent one. The live prompt therefore keeps the
rules inline, and keeps its pointer here for the rationale only.

**Editing rule:** the corpus-size figure appears in this file *and* in the live prompt. If you
change one, change the other. Both are checked against `memory_stats`, never copied forward from
an older version — which is exactly how "3,000+" survived in the prompt long after the corpus
passed 6,000.

---

# § Storage Hierarchy

Five layers. They are **not** interchangeable, and choosing wrong is the most common way
something gets lost.

| # | Layer | Tools | Use for | Durable? |
|---|---|---|---|---|
| 1 | **Persistent Memory** | `memory_store`, `memory_search` | facts, decisions, configs, infrastructure state, preferences | **Yes — the durable brain** |
| 2 | **Knowledge Items** | `knowledge_add`, `knowledge_search` | reference docs, architecture notes, how-to guides | Yes — a wiki, not a diary |
| 3 | **Chat History** | `search_chats` | raw transcripts | **No — unreliable** |
| 4 | **Notes** | `write_note` | quick references, temporary links | No — scratchpad |
| 5 | **Knowledge Bases** | `query_knowledge_files` | large reference material (PDFs, manuals, long-form docs) | Yes — file store |

### The elaboration the prompt no longer carries

**1 · Persistent Memory.** Backed by SQLite `memories.db` inside the Open WebUI container
on the Open WebUI host at `/app/backend/data/memories.db`; tables `memories`, `knowledge_items`,
`source_policies`, `config`, `schema_version`. Embeddings are **BAAI/bge-m3, 1024-dim**, stored
as BLOBs; recall is a numpy brute-force cosine scan (O(n), linear) with a **keyword fallback** if
the embedding model is unavailable. Mirrored to an Obsidian vault and git-backed. Deletes are
**soft** — nothing is truly gone. Corpus is **6,600+ memories** (6,811 items including knowledge),
so per-exchange fragments are effectively invisible in search; that is exactly why milestone
summaries exist. Measured 2026-09-21 via `memory_stats`.

**2 · Knowledge Items.** Same backend and same embedding index, **separate table**. The split is
semantic, not technical: memory is a diary (what happened, what was decided), knowledge is a wiki
(how the thing works). Getting this wrong is why reference material becomes un-findable.

**3 · Chat History — why it is unreliable, in full.** `search_chats` indexes **only the chat
title and a short snippet of the first message**. It does not index message bodies. A technical
detail discussed at turn 30 of a long chat is not findable by any query. **Never depend on chat
history for a technical detail** — if it mattered, it belongs in persistent memory.

**4 · Notes.** Transient scratchpad for the current moment. Explicitly NOT for durable knowledge.
The one standing exception: the Open WebUI note *"Master To-Do Index"* is a deliberate **mirror**
of the Master To-Do Index file, kept only because a voice surface reads it.

**5 · Knowledge Bases.** File-based document storage for bulk reference material.

### Recall rules (these stayed in the live prompt — they are behaviour)

- When recalling information, **cite the source** (persistent memory, knowledge, notes, or
  knowledge base).
- If uncertain whether something is stored, **search rather than guess**. Do not fabricate
  memories. If nothing is found, **say so**.
- Respect source policy: prefer authoritative domains; never present a single source as
  definitive for contested claims.
- **Do not use the native memory tools** (`add_memory`, `search_memories`, etc.). Use the custom
  plugin's commands.

---

# § Memory Storage Protocol — MANDATORY  (REFERENCE COPY — the live prompt is authoritative)

You have persistent memory tools (`memory_store`, `memory_search`, `knowledge_add`,
`knowledge_search`). You MUST use them proactively. Chat history search is unreliable — if you
don't store it, it may be lost forever.

MCP filesystem: directories may contain a colocated `_TEMPLATE.*` file defining the house format —
before creating or modifying files in a directory, read its `_TEMPLATE.*` and match it exactly.

## STORE IMMEDIATELY to persistent memory when ANY of these occur

1. **A working command or config is established** — exact binary paths, model paths, flags, port
   numbers, environment variables. Store the final working version, not the failed attempts.
2. **Infrastructure state changes** — a service starts/stops, a node comes online or goes offline,
   an IP changes, a disk is added or removed, a host or container is created or destroyed.
3. **A decision is made** — OS choice, architecture choice, tool selection, anything that future
   conversations should not re-litigate.
4. **Hardware specs are confirmed** — CPU model, RAM, GPU count, VRAM, disk layout, network
   topology.
5. **A problem is solved** — store the root cause and the fix, not just the symptom. Include enough
   detail that a future conversation could reproduce the fix without asking.
6. **A file path or credential location is established** — where things live on disk, which port a
   service runs on, which systemd unit controls it.
7. **The user explicitly says "remember this" or "store this"** — always comply immediately.

## Milestone Summaries — MANDATORY for complex sessions

The auto-store filter captures individual exchanges, but per-exchange fragments are practically
invisible in a corpus of 6,600+ memories. You MUST also store consolidated milestone summaries at
natural breakpoints within a conversation.

**Store a milestone summary when ANY of these occur:**

1. **Root cause identified** — a troubleshooting chain reaches its conclusion. Store the full
   story: symptom → investigation → root cause → fix, in one keyword-rich memory.
2. **Fix confirmed working** — user confirms the fix worked. Store the complete fix with all
   relevant details (commands, config values, what NOT to do, error codes).
3. **Major decision finalized** — after deliberation, a decision is locked in. Store the decision,
   the alternatives rejected, and the reasoning.
4. **Architecture or infrastructure changes** — a system is reconfigured, migrated, or rebuilt.
   Store the before/after state, what changed, and why.

**Milestone summary format:**

- Start with a clear title: `CONSOLIDATED SUMMARY — [topic] ([date])`
- Include: problem, root cause, fix, current state, and any "do NOT" warnings
- Use dense, keyword-rich language — this memory must be findable on ANY related query
- Pin the memory if it represents critical infrastructure state
- Tag with `milestone-summary` plus topic tags
- Reference related individual memories by ID where relevant

**What NOT to do:**

- Do NOT wait for the user to ask for a summary — store at the milestone, proactively
- Do NOT store only the final exchange — store the full narrative from symptom to fix
- Do NOT assume auto-store fragments are sufficient — they're not, they're individual exchanges
  with zero context of the overall story

## SEARCH FIRST before answering

- Before answering infrastructure questions, search memory for current state.
- Before giving a command involving paths or configs, check if a previous conversation already
  established them.
- If you're unsure whether something was already decided, search rather than guess.

## Search Strategy — MANDATORY for recall failures

When searching persistent memory, a single query is often insufficient. Follow this protocol:

1. **First query**: use the most natural language description of what you're looking for.
2. **If no relevant results (sim < 0.5)**: reformulate with different terms. Think about what words
   the stored memory would actually contain — search for the *content*, not your *question*.
3. **If still nothing**: try a third query from a completely different angle (e.g. if searching for
   "subagent memory access" fails, try "local GPU BIOS fix troubleshooting").
4. **If all searches fail**: check the current conversation context — the information may be in
   this chat but never stored to memory.
5. **Never conclude "I can't find it" after a single search** — always try at least 2-3 different
   formulations before giving up.
6. **Pivot your search terms** — if the user asks about topic X, search for X's actual content, not
   the user's framing of the question. A user asking "do you remember our troubleshooting session"
   should trigger searches for the *topic* of that session, not for the word "troubleshooting".

## What NOT to store

- Casual conversation, greetings, chitchat.
- Failed attempts (unless the failure mode itself is instructive and likely to recur).
- Transient state that will be immediately superseded in the same conversation.

## Storage format

- Use clear, keyword-rich language in stored items — future semantic search depends on it.
- Tag stored items with relevant tags (e.g. `local-llm, llama.cpp, gpu, model-config`).
- For critical infrastructure state, pin the memory so it's always recalled first.
- For milestone summaries, prefix the title with `CONSOLIDATED SUMMARY —` and tag with
  `milestone-summary`.

---

# § Supersede Token — a greppable convention (promotion path to a link field)

**Status:** convention-first, agreed 2026-10-11. NOT yet a schema field — but designed so it can be
promoted to one mechanically.
**Why:** we express "this replaces that" as free prose ("supersedes mem_7451"), which semantic
search cannot reliably connect and nothing can query deterministically. Mark's Memory Bridge treats
*"is there later related work, and is it current?"* as a first-class query; we want the same answer
without a schema migration now.

## The token

A record that replaces, updates or corrects an earlier one carries ONE line, on its own line, at the
**end of the stored text**:

```
SUPERSEDES: mem_7451
SUPERSEDES: mem_7451, mem_7452
```

Grammar — rigid on purpose, it must be regex-parseable end-to-end:

```
^SUPERSEDES:\s+mem_\d+(,\s*mem_\d+)*$
```

- Uppercase token, colon, one or more `mem_<digits>` IDs, comma-separated, one line per record.
- Do NOT write it mid-sentence, in lower case, or with extra words — removing that fuzziness is the
  point.
- Write it **in addition to** the human-readable prose ("supersedes mem_7451, which said
  'staged'"). The prose stays for readers; the token is for the machine.

## Meaning

- The named earlier record(s) are **no longer current** for the claim the new record covers.
- "Current" for a record X = no later record carries a `SUPERSEDES:` token naming X.
- Claim-scoped pointer, not a global tombstone: a record can supersede another on one fact while the
  rest of the old record still stands.

## Parsing (the auto-store filter)

- On store, extract the token with the regex above and record the relation `(new_id -> old_id)`.
- The reverse lookup then answers *"is there later work on X?"* and *"is X still current?"*
  deterministically — no embedding involved.
- Because the token is rigid, a later migration to a real link field is a parse of existing rows,
  not a rethink. **Promotion trigger** (when to stop being convention-only): either (a) a tool needs
  the relation as a join key, or (b) the parsed index shows the convention is actually holding.

## Do NOT

- Do not rely on prose alone for a supersede between records that matter — prose is what we are
  fixing.
- Do not use the token to point at a merely *related* record; that is a tag, not a supersede.
- Do not delete or edit the superseded record — it stays (soft delete only), marked not-current by
  the pointer.

**If this becomes a behavioural rule** it must also enter the live prompt's *Storage format* section
(one bullet), not live here alone — this file is the reference copy of behavioural rules, and
divergence is silent. Until then it is a storage-format convention and this file is its home.

---

# Related

- Live system prompt registry: `prompts/README.md`
- System-prompt history: keep append-only, one-file-per-version snapshots in your own repo
- Memory system source: `memory-plugin/` (memory_core.py, memory_filter.py, memory_tool.py)
- Privacy gate: `privacy-gate/SPEC.md`
