# Contributing

Thanks for looking. This project is opinionated on purpose; the notes below save everyone
time.

## House rules

1. **The repo contains the system, never the deployment.** Read `docs/sanitisation.md`
   before your first commit. No credentials, private addresses, hostnames, personal data
   or business identifiers — ever. A pattern sweep before you push is not optional.
2. **Adopt, don't build.** Before adding code, ask whether a standard project already
   fills the seat. The core stays thin; parts are swappable.
3. **One authoritative source.** Where something exists in two places, make it explicit
   which wins. For prompts, the live copy wins and everything else is derived — and
   derived copies are written by one script, never by hand.
4. **Edit sources, not generated output.** Several files here are generated. The header of
   each says so. Hand-editing one is a silent revert waiting to happen.
5. **Verify, don't claim.** State how you checked something. "Should work" is not a test
   result. Machine output is evidence; confidence is not.
6. **Additive migrations only.** Database schema changes must be non-destructive.
7. **Never commit a `.env`.** Commit the `.env.example` change instead.

## Pull requests

- Keep the diff tight; one concern per PR.
- Explain *why*, not just *what*. The interesting part is usually the trade-off you chose.
- If you change behaviour, update the doc that describes it — `core/SPEC.md` is the
  canonical schema, and stale docs are treated as bugs.
- If you touch a security-relevant component (see `SECURITY.md`), say so in the PR, and
  describe the failure mode you considered.

## Adding an add-on

The bar for `addons/` is lower than for the core — that is the point of the split — but:

- it must be removable, and the core must never depend on it;
- it must carry its own README: what it is, what it needs, how to adapt it;
- it must ship with **template config**, not your working config;
- if it is a published reference rather than a working product, say so plainly.

## Reporting

Bugs and security issues are different paths — see `SECURITY.md` for the private route.

## Style

- Shell: `set -euo pipefail`, quote your variables.
- Python: standard library first; declare anything else in `requirements.txt`.
- Comments explain *why*. The *what* is already in the code.

## License

Contributions are accepted under GPL-3.0, matching the project.
