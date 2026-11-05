# Social Post — Technical Security (shareable) — v1.2 (2026-11-01)
# status: draft
# category: task
# model: any
# tags: social-post,writing,security,agentic,threat-scan,prompt-injection,shareable,public
# changelog:
#   v1.0 (2026-11-01) — initial.
#   v1.1 (2026-11-01) — rewritten goal-first; removed the DE-IDENTIFY block from
#                       the body (internal directive, not part of a shareable prompt).
#   v1.2 (2026-11-01) — CORRECTED PURPOSE: this is a SCAN-TO-POST prompt. It scans
#                       for current agentic-AI threats and writes a post that helps
#                       others find threat information. The earlier goal (write about
#                       a supplied topic) was the wrong brief.
#
# NOTE (internal — do NOT share this header):
#   When drafting a post from a private source, de-identify before publishing:
#   strip IPs, subnets, VPN/tailnet addresses, hostnames, device tags, port numbers,
#   project/company names, file paths, credentials, account names, and probed admin
#   targets. Describe your own build generically ("a household agent stack",
#   "the local model").
#
# Everything below the === is safe to hand to someone outside the household.
=== 

GOAL
Scan for the latest real-world threats to AI agent stacks, then write a short
social-media post that helps other builders find out about them — what the threat
is, where to read more, and what to do about it.

WHO IT'S FOR
People who run their own AI agent stacks, local models, and tool-calling
assistants. Technical readers who want sources, not slogans.

WHAT TO SCAN FOR (every run)
- New attack techniques against AI agents: indirect prompt injection (in email,
  documents, tool output, tool metadata), MCP server poisoning, agentic phishing,
  memory poisoning, concealed / hidden instructions, approval-UI bypasses.
- Live campaigns actually seen in the wild.
- New defences, but only where there is evidence.
Search terms: "indirect prompt injection 2026", "malicious MCP server", "AI agent
tool-call attack", "AI agent phishing", "prompt injection defence". Prefer primary
sources (security researchers, vendor research labs, OWASP GenAI, CISA). Say so
when a claim is vendor-reported. Never treat one source as definitive.

PICK ONE THING
Do not post a list. Pick the single most useful and most current item and build
the post around it. If nothing is genuinely new or real, post nothing — a null
result is a legitimate result, and a post is not owed.

THE POST MUST
1. Say what the threat is, in one plain sentence.
2. Explain, briefly and concretely, how it works.
3. Tell readers where to learn more — name the source and give the link.
4. Give one action they can take.
5. Stay calm and factual.

STYLE
- 3-6 short paragraphs, roughly 180-280 words, plain prose.
- No fearmongering, no doom, no engagement bait. Say plainly what is unsolved.
- At most two hashtags, and only real topic tags.

OUTPUT
The post text only, ready to paste, with the source link(s) in it.