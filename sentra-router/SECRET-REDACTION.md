# Secret Detection & Redaction (router)

The router's `privacy_gate` is **secret-shape detection**. It is deliberately separate
from the memory privacy gate (`../privacy-gate/`) — they protect against different things
and must not be conflated.

| | `privacy_gate` | `memory_privacy_gate` |
|---|---|---|
| Watches for | secret-shaped strings in the outgoing message | tier tags on recalled memory |
| Acts on | the newest user message | the injected recall block |
| On match | force the local tier (or deny if local is down) | strip the snippet before cloud |

## Why it exists

Every request that goes to a cloud tier leaves your network. If a user pastes an API key,
a token, or a private key into a chat, that is a credential leaving the building — and
the user very often will not notice they did it. The gate is a backstop for that mistake.

## Behaviour

Configured in `config.json`:

```json
"privacy_gate": {
  "enabled": true,
  "patterns": ["…regex list…"],
  "on_match": "local_only",
  "local_down_action": "deny"
}
```

- **`on_match: local_only`** — a detected secret forces the request to the **local tier**.
  The request still gets answered; it just does not leave your network.
- **`local_down_action: deny`** — if the local tier is unavailable, the request is refused
  with a hard `403 privacy_deny` rather than falling through to a cloud tier. Failing
  closed is the whole point: a silently degraded privacy gate is worse than no gate,
  because it is trusted.

The pattern list covers common credential shapes — assignment-style
`api_key = …` / `password: …` lines, provider key prefixes, JWT-shaped strings, bearer
tokens, and PEM private-key headers.

## Design notes

- **Detection is shape-based, not semantic.** It catches things that *look* like
  credentials. It will not catch a secret written out in prose. Treat it as a backstop,
  not a guarantee.
- **Scan scope matters.** The conservative choice is to scan the newest user message only
  — predictable and low-surprise. Extending to the whole outgoing message array catches a
  secret sitting in pasted history instead, at the cost of more false positives. Choose
  deliberately and document which you chose.
- **A placeholder in an answer is expected, not a bug.** When a value is replaced with a
  placeholder, that placeholder may appear in the response. It is cosmetic, and it is
  evidence the gate fired.
- **False positives are the real cost.** A pattern broad enough to catch everything will
  force perfectly innocent traffic onto the local tier. Prefer precise, high-confidence
  shapes.

## Testing

Test with fixture data only — never a real credential. Verify the three interesting paths:

1. secret-shaped content, local tier up → answered locally, nothing egressed;
2. secret-shaped content, local tier down → hard deny (not a cloud fallback);
3. clean content → routes normally, zero behavioural change.
