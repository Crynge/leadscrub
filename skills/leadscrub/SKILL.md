---
name: leadscrub
description: Clean a lead list or email list CSV offline — exact and near dedupe, email syntax checks, role-account (info@/sales@), disposable-domain, free-mail and domain-typo flags, name and company normalisation, clean.csv plus an explained rejects.csv. Use when the user shares a lead/contact CSV, wants list cleaning or scrubbing before cold email, a sequencer or a CRM import, asks how much of a list is duplicates or junk, or wants CRM hygiene. Local only; syntax/heuristics, not mailbox verification.
---

# leadscrub

Run the local `leadscrub` CLI (this repo) on the user's CSV and brief
them from its JSON summary and reject report. Never eyeball a list and
declare rows good or bad when the tool can cite lines and reasons.

## Running it

From the repo root (no install or dependencies needed):

```bash
PYTHONPATH=src python3 -m leadscrub clean <leads.csv> --out-dir <out> --json
# colder/stricter list:   --strictness strict     (drops free mail, typos, incomplete)
# keep everything flagged: --strictness lenient
# their own blocklist:     --disposable-file domains.txt
```

- Default `standard` suits most outbound lists. Ask (or state your
  assumption) before going `strict` on a list where Gmail addresses
  might be legitimate — founders, consultants, event signups.
- If column detection errors, it lists the headers seen. Tell the user
  which column to rename; don't silently rewrite their CSV.
- Dedupe is first-row-wins. If one source is better than another, say
  so and suggest sorting best-first before re-running.

## Briefing the user

- Lead with rows in, clean, rejected, and the top reject reasons.
  Name the flags still on kept rows (free mail, possible typos,
  missing company) — clean does not mean perfect.
- Point at `rejects.csv` for every dropped row, and spot-check
  `duplicate_person` rejects with the user: same name + domain can be
  two real people.
- Typo suggestions (`gmial.com -> gmail.com`) are in `suggested_email`
  and were **not** applied. Never apply them without the user's
  explicit say-so, row by row or as a stated batch decision.

## Hard limits

- Syntax and heuristics only. Never call a surviving address
  "verified", "deliverable" or "valid inbox", and never promise a
  bounce rate. If they need live verification, this is the pass
  *before* spending those credits.
- Lead lists are other people's contact data: keep them local, don't
  paste rows into external services, don't commit them to git, and
  quote only the minimum rows needed to explain a finding.
- Cleaning a list is not permission to mail it. Don't help evade
  consent, suppression or unsubscribe obligations.
