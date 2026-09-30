# Sanitisation Policy — what must never be committed

**This repository is public.** Everything here is permanent once pushed: git history
keeps it, forks keep it, and mirrors keep it even after you delete the file. Treat every
commit as irreversible publication.

The rule is simple: **the repo contains the system, never the deployment.**

## Never commit

| Category | Examples | Why |
|---|---|---|
| Credentials | API keys, tokens, passwords, private keys, `.env` | obvious; history makes them permanent |
| Private addresses | `192.168.x.x`, `10.x.x.x`, `172.16-31.x.x`, tailnet ranges | maps the internal network |
| Tailnet / VPN names | `*.ts.net`, funnel hostnames, mesh IPs | remote-access path to your house |
| Hostnames | personal host names, container/LXC IDs, cluster node names | identifies the deployment |
| Personal data | names, emails, phone numbers, addresses, dates of birth | third-party privacy, not just yours |
| Physical identifiers | MAC addresses, serial numbers, disk serials | device fingerprinting |
| Business identifiers | business name, customer names, domain names | commercial confidentiality |
| Location | suburb / city, coordinates, "the house on X street" | safety |
| Internal paths | absolute paths naming your host layout | attack surface |
| Config that is really state | filled-in config with your values | drift + leakage |

## Use placeholders instead

| Instead of | Use |
|---|---|
| `http://192.168.1.50:8080/v1` | `http://llama-server:8080/v1` (a container name) or `{{LOCAL_LLM_BASE_URL}}` |
| a real email | `admin@localhost.local` |
| a real hostname | a generic role name (`sandbox-host`, `webui-host`) |
| a person's name | `{{USER_NAME}}` |
| an absolute host path | a repo-relative path |

Container names and service names are safe — they resolve only inside the compose network
and reveal nothing about your LAN.

## The one deliberate exception

The copyright holder's name in `LICENSE` and the SPDX headers is intentional. GPL expects
a named holder, and the repository owner is public by definition. That is attribution, not
a leak — do not "fix" it.

## Before you push — the checklist

1. **Diff every file you touched**, not just the ones you meant to touch.
2. **Grep the whole tree** for the categories above — a pattern sweep, not eyeballing.
3. **Check the staged set** (`git diff --cached`), and remember `git add -A` happily
   stages a `.env`.
4. **Scan the history**, not only the current tree, if this is the first sanitised push.
5. If something did leak: **rotate the credential first**, then rewrite history. Deleting
   the file is not enough — the old commit still contains it.

## Notes for this repo

- `addons/` are published as **templates and reference implementations**, not as the
  maintainer's working deployment. Personal values are stripped, not renamed.
- The prompt library publishes **sources and builders**, not generated personas — a
  generated persona bakes in an account's name and pronouns.
- Anything that was live runtime state (logs, incident records, runbooks, network maps)
  is deliberately left out. It documents a particular deployment, not the system.
