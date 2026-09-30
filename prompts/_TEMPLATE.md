# Prompt Card Template — v1.0 (2026-09-08)

House format for every prompt in this library. Before creating or editing a
prompt file, read this and match it exactly.

## Layout

Every prompt card is ONE file with TWO parts separated by a `===` line:

1. **Header** (above `===`) — metadata + changelog. Commented with `#` so it
   never leaks into the prompt body when pasted.
2. **Body** (below `===`) — the actual prompt text, copied verbatim into the
   target prompt field (Open WebUI system/model prompt, a sub-agent task, etc.).

## Header fields

```
# <Prompt Name> — v<major>.<minor> (<YYYY-MM-DD>)
# status: draft | active | deprecated
# category: persona | task | agent | workflow
# model: any | <specific model id>
# tags: comma,separated
# changelog:
#   v1.0 (YYYY-MM-DD) — <what changed>
===
```

| Field      | Allowed values / notes                                              |
|------------|---------------------------------------------------------------------|
| Name       | Human-readable, stable. Do NOT rename across versions.              |
| version    | `major.minor`. Major = breaking/restructure; minor = tweak/addition. |
| date       | ISO date of THIS version.                                           |
| status     | `draft` (unproven) · `active` (in use) · `deprecated` (superseded). |
| category   | `persona` · `task` · `agent` · `workflow`.                           |
| model      | `any`, or a specific model id if the prompt is tuned for one.        |
| tags       | Comma-separated, no spaces. For searchability.                       |
| changelog  | One `#   vX.Y (date) — note` line per version, newest LAST.         |

## Versioning rules

- **One file per prompt.** The filename is stable (e.g. `code-review.md`),
  never versioned in the name. Version lives in the header.
- **To alter a prompt**: edit the body, bump the version, update the date,
  and append a changelog line. Use targeted edits (`edit_file`) rather than
  full rewrites so diffs stay reviewable.
- **To deprecate**: set `status: deprecated` and add a changelog line pointing
  at the replacement. Do NOT delete the file — history is the point.
- **To supersede entirely**: mark old `deprecated`, create a new file with a
  new name, cross-reference both in their changelogs and in `README.md`.

## File placement

Save into the category subdirectory that matches the `category` field:

- `personas/`   — character/role prompts (briefing style, tone, persona).
- `tasks/`      — single-purpose task prompts (code review, summarise, etc.).
- `agents/`     — sub-agent / delegation prompts (self-contained, tool-bearing).
- `workflows/`  — multi-step runbooks (a sequence of prompts/steps).

## Workflow

1. New prompt → copy this template's header, fill it in, write the body.
2. Add the prompt to `README.md` (the index) with a one-line purpose + status.
3. When a prompt changes, bump version + changelog; keep README status accurate.

## Related

- System prompt (the main Open WebUI system prompt) is versioned SEPARATELY as
  file-per-version snapshots in your own append-only history directory — see its own
  convention there. This library is for reusable prompts, not that artifact.
