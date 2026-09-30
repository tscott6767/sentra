# Security Policy

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Report it privately — use GitHub's private vulnerability reporting on this repository,
or contact the maintainer directly. Include:

- what the problem is, and where (file / component),
- how to reproduce it,
- what an attacker gains,
- any suggested fix.

You will get an acknowledgement, and credit if you would like it.

## Please do not test against other people's deployments

Sentra is self-hosted. If you want to test something, stand up **your own** instance —
do not probe a running deployment you do not own.

## Scope — what is security-relevant here

| Component | Why it is sensitive |
|---|---|
| `privacy-gate/` | a bug here means private content reaches a cloud provider |
| `sentra-router/` (`privacy_gate`, `strip_local_only`) | the enforcement point for both privacy mechanisms |
| `mcp-exec/` | runs code; a bypass of the allowlist or rlimits is serious |
| `memory-plugin/` | holds everything the system remembers |
| `addons/voice-satellite/` | if exposed, an unauthenticated voice endpoint can read files and write to your to-do inbox |

## The project's stance

**Fail closed.** Where a security decision has a safe default and an unsafe one, this
project takes the unsafe-looking-but-safe option and documents it. Two examples worth
knowing:

- If the local model tier is down and a request contains a detected secret, the router
  **denies** the request rather than falling through to a cloud tier.
- The reserved `household` privacy tier is **stripped before cloud** — treated as
  restrictive — rather than assumed permissive, because that is the safe default for a
  reserved value in a security gate.

**No secrets in the repo.** No key, token, private address, hostname or personal detail is
committed. If you find one, treat it as a vulnerability and report it privately — see
`docs/sanitisation.md` for the full policy.

**Secrets belong in `.env`.** Provider keys are referenced by environment-variable *name*
in config, never inlined. The system prompt also instructs the assistant to store *where* a
credential lives, never *what* it is.

## Hardening checklist for your own deployment

1. Generate a long random `ROUTER_API_KEY`; never reuse a provider key for it.
2. Leave the exec sandbox bound to the internal Docker network. Do not publish its port.
3. If you expose a voice endpoint beyond your LAN, put authentication **and** rate limiting
   in front of it, and remember it can read files and append to your inbox.
4. Keep `.env` at mode 600 and out of any backup that leaves the host.
5. Review the privacy gate's pattern list against your own false-positive tolerance.
