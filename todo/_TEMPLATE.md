# To-Do List Template — house format for the to-do directory

Copy this structure for every new non-project list. One file per topic.

# To-Do — [Topic Name]

**Purpose:** one line — what this list covers
**Linked to:** project / roadmap / tracker entry, or "—" for standalone
**Created:** YYYY-MM-DD · **Last updated:** YYYY-MM-DD · **Status:** 🔴 active / 🟡 winding down / 🟢 done-archivable

## Open
- [ ] Item — action starts with a verb. Optional: (due date / note)

## Parked / Maybe
- Ideas and deferred items — not now, but don't delete

## Done
- [x] Item (completed YYYY-MM-DD)
- Prune Done to the last ~10 on each update; older completions noted in Log

## Log
- YYYY-MM-DD — one line on what changed (added / completed / pruned)

---

## RULES
- One topic per file, kebab-case filename: caravan-trip.md, household.md, storage-move.md
- Every edit updates "Last updated"
- Checked items move to Done with the completion date; never silently delete an open item — move it to Parked instead
- PROJECT to-dos do NOT live here — they live as TODO.md inside each project's own directory (for example `notes-app/TODO.md`). This directory is for non-project lists only
- Every list must be registered in `_INDEX.md` in this directory — the canonical Master To-Do Index. The Open WebUI note "Master To-Do Index" mirrors it and is kept so the car's `notes_lookup` keeps working; if the two ever disagree, the FILE wins
- ⏰ = prod-flag: prefix an open item's text with ⏰ to have the To-Do Prod automation (Mon/Wed/Fri/Sun 08:00) nag about it every run; unflagged recent additions appear briefly after they're added. ⏰ stays until the item is done or the operator removes it
- **REMINDERS DO NOT LIVE IN THESE LISTS.** A reminder is a line in `inbox.md` carrying a `⏳` due stamp; the 15-minute checker reads `inbox.md` and nothing else. Format, the `⏳`/`⏰` distinction and the checker's behaviour: **`REMINDERS.md`**. Getting this wrong is silent — a `⏰` line will never ring, and a `⏳` line on any list other than `inbox.md` will never be seen.
