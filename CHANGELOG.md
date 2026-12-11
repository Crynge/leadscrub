# Changelog

## 0.1.0 — 2026-12-11

First release.

- Tolerant CSV ingestion: email/first/last/full-name/company/title header
  variants, comma/semicolon/tab/pipe, UTF-8/UTF-16/cp1252, unmapped
  columns preserved, and an error that lists the headers actually seen
  when no email column is found.
- Email syntax checking with a specific reason per reject; role-account
  (`info@`, `sales-team@`, `no-reply@`…), disposable-domain (small bundled
  list, extensible via `--disposable-file`), free-mail and
  likely-domain-typo flags. Typo suggestions are written to
  `suggested_email` and never applied.
- Exact dedupe (case-insensitive, Gmail dot/tag folding) and near dedupe
  (same normalised name + domain), first row wins, rejects cite the
  surviving source line.
- Name casing (hyphens, apostrophes, `Mc`, particles, deliberate mixed
  case preserved) and company suffix normalisation (Inc/Ltd/GmbH/LLC/
  Pvt Ltd/Plc/SARL/BV/AG and friends).
- `clean.csv` + `rejects.csv` + `summary.txt`, `--json` summary,
  lenient/standard/strict strictness with per-check overrides, and a
  `--max-reject-pct` exit-code gate. Fully offline; syntax and heuristics
  only, no mailbox-verification claims.
- Synthetic messy sample list and a bundled Agent Skill
  (`skills/leadscrub/SKILL.md`).
