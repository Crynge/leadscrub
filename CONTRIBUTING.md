# Contributing

Thanks for looking. leadscrub is deliberately small: Python 3.11+,
standard library only, no network calls, no API keys. PRs that keep it
that way are very welcome.

## Setup

```bash
git clone https://github.com/Crynge/leadscrub.git
cd leadscrub
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

No install step, no dev dependencies.

## Especially welcome

- **Header shapes from the wild** — sequencer, CRM and event-platform
  exports, non-English headers. Send a header row plus two or three
  *invented* data rows; never a real lead list.
- **Name and company cases** the normaliser gets wrong (invented
  examples), and company suffixes from more countries.
- **New checks**, if every reject carries a reason a human can act on,
  the check respects strictness, and it comes with a test.

## Ground rules

- Language stays honest: syntax and heuristics, never "verified",
  "valid inbox" or deliverability promises. No network calls, ever —
  that's the product.
- Never auto-correct an email address. Suggest; let a human decide.
- Nothing is dropped silently: every rejected row lands in
  `rejects.csv` with its source line and reason.
- The bundled disposable list stays small and well-known; long
  blocklists belong in the user's `--disposable-file`, not this repo.
