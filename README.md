# leadscrub — lead list cleaning & email list scrubbing for CSVs (dedupe, cold email / CRM hygiene)

**Clean a lead list CSV before it touches your sequencer or CRM — dedupe, email syntax, role-account and disposable-domain flags, name and company normalisation — fully offline, with a reject report that explains every single dropped row.**

No API key, no credits, no uploading somebody else's contact list to a SaaS tool to find out `info@` isn't a person. You get `clean.csv` (enrichment-ready), `rejects.csv` (every dropped row, with the reason and the source line), and a summary.

**Honest limits, up front:** leadscrub does **syntax checking and heuristics only**. It does not verify that a mailbox exists, accepts mail, or belongs to the named person — that requires live SMTP/API verification, and this tool makes no network calls at all. Think of it as the free local pass you run *before* you spend verification credits, so you don't pay to verify duplicates, `sales@`, and `gmial.com`.

## Free — no key, no uploads

leadscrub is **100% free and MIT-licensed**, with **no API key, no account, no paid service, no credits, no telemetry, and no AI layer**. It is deterministic Python (standard library only) that runs fully offline: **your lead data never leaves your machine** — not the rows, not the domains, not even aggregate counts. There is nothing to opt out of, because there is no network code to opt out of.

That is a deliberate choice, not a missing feature. Lead cleaning is rules work — syntax, dedupe, known patterns, normalisation — so an LLM would add cost, latency and non-determinism to answers that should be exact and reproducible, and contact lists are exactly the kind of sensitive data you should not be pasting into someone else's service. Every feature in this README works with no key and no connection; the same input always produces the same `clean.csv` and the same explained `rejects.csv`.

## Who it's for

- **Outbound / cold email teams** merging conference lists, webinar exports, partner lists and old CRM dumps that overlap in ways nobody documented.
- **RevOps and CRM hygiene work** — a repeatable, explainable clean before import, where "why was this row dropped?" has an answer in a file, not in someone's memory.
- **Founders and marketers** who bought or inherited a list and want to know how much of it is duplicates, shared inboxes and typos before mailing it.
- **Anyone who can't upload the list** — client data, NDA, GDPR caution. It runs on your machine; nothing leaves it.

## Quick start

Requires Python 3.11+. No dependencies, install-from-clone only.

```bash
git clone https://github.com/Crynge/leadscrub.git
cd leadscrub
pip install -e .          # or skip this and use: PYTHONPATH=src python3 -m leadscrub ...
leadscrub clean examples/messy-leads.csv
```

Then run it on your own list:

```bash
leadscrub clean leads.csv --out-dir cleaned/
leadscrub clean leads.csv --strictness strict --json | jq .reject_reasons
leadscrub clean leads.csv --disposable-file my-blocklist.txt --max-reject-pct 30
```

## What the output looks like

Real output from the synthetic sample in `examples/` (invented people and companies, deliberately messy — 19 rows in):

```text
leadscrub summary
=================
Source:     messy-leads.csv  (strictness: standard)
Rows in:    19
Clean:      10 (52.6%)
Rejected:   9

Why rows were rejected (see rejects.csv for every row):
      2  duplicate_email
      2  invalid_email_syntax
      2  role_account
      1  disposable_domain
      1  duplicate_person
      1  missing_email

Flags on rows that were kept (flags column in clean.csv):
      2  missing_company
      1  free_mail
      1  missing_name
      1  missing_title
      1  possible_domain_typo

Syntax and heuristics only, fully offline — leadscrub does not verify that a mailbox exists or accepts mail. Typo suggestions are never applied automatically.

Wrote leadscrub-out/clean.csv, leadscrub-out/rejects.csv, leadscrub-out/summary.txt
```

`clean.csv` starts like this — note `JOHN SMITH / ACME, INCORPORATED`, `mary-jane o'brien / Globex gmbh` and `MCDONALD` fixed, the unmapped `Source` column preserved, and `source_line` pointing back at the original file:

```csv
email,first_name,last_name,full_name,company,title,domain,flags,suggested_email,source_line,Source
john.smith@acme.com,John,Smith,John Smith,ACME Inc,VP Sales,acme.com,,,2,conference
maryjane.obrien@globex.de,Mary-Jane,O'Brien,Mary-Jane O'Brien,Globex GmbH,Head of Marketing,globex.de,,,7,conference
robert.mcdonald@initech.com,Robert,McDonald,Robert McDonald,Initech LLC,CTO,initech.com,,,8,webinar
priya@brightpath.in,Priya,Sharma,Priya Sharma,Brightpath Technologies Pvt Ltd,Founder,brightpath.in,,,9,referral
```

And nothing disappears silently. `rejects.csv`:

```csv
source_line,email,first_name,last_name,company,title,reason,detail,flags,suggested_email
3,john.smith@acme.com,John,Smith,Acme Inc,VP Sales,duplicate_email,same inbox as line 2,,
4,jsmith@acme.com,John,Smith,Acme Inc,VP Sales,duplicate_person,same name + domain as line 2 (--no-near-dedupe to keep both),,
5,info@acme.com,,,Acme Inc,,role_account,"info@ is a shared inbox, not a person (--keep-role-accounts to keep)",role_account;missing_name;missing_title,
```

## What it checks

| Check | What happens |
|---|---|
| **Column detection** | Tolerant headers: `Work Email` / `E-mail Address` / `email_address`, `Given Name`, `Surname`, `Contact Name` (split for you), `Organisation` / `Account`, `Job Title` / `Position`. Comma, semicolon, tab or pipe; UTF-8/UTF-16/cp1252. No email column → an error listing the headers it actually saw. Unmapped columns are preserved in `clean.csv`. |
| **Email syntax** | One `@`, sane local part (no leading/trailing/doubled dots), valid domain labels, a real-looking TLD, length limits. Each reject names the specific problem. |
| **Exact dedupe** | Case-insensitive, plus Gmail folding: `mike.jones+news@gmail.com` and `mikejones@googlemail.com` are one inbox. No such assumption for other providers. |
| **Near dedupe** | Same normalised name (accent/case/punctuation-folded) **+ same domain** — `john.smith@` vs `jsmith@` at one company. First row wins; the reject cites the line it duplicates. `--no-near-dedupe` to disable. |
| **Role accounts** | `info@`, `sales@`, `support@`, `no-reply@`, `hr@`, `sales-team@` and friends — shared inboxes, not people. |
| **Disposable domains** | A **small** bundled list of well-known throwaway providers (mailinator, guerrillamail, yopmail…). Not exhaustive and not pretending to be — extend it with `--disposable-file`. |
| **Free mail** | gmail/yahoo/outlook/icloud etc. flagged, so a "B2B list" that's 40% Gmail is visible at a glance. |
| **Domain typos** | `gmial.com → gmail.com`, `hotmial.com`, `outlok.com`… Written to `suggested_email`, **never applied automatically**. Only well-known free-mail domains are ever suggested — guessing that `acmee.com` meant `acme.com` would be inventing a company. |
| **Name normalisation** | `JOHN` → `John`, `mary-jane` → `Mary-Jane`, `o'brien` → `O'Brien`, `MCDONALD` → `McDonald`, particles kept lower (`van der`), deliberate mixed case (`DeShawn`) left alone. |
| **Company normalisation** | `Incorporated` → `Inc`, `Limited` → `Ltd`, `Pvt. Ltd.` → `Pvt Ltd`, `gmbh` → `GmbH`, `L.L.C.` → `LLC`, plus Plc/Corp/SARL/BV/AG/Pty Ltd/LLP, stray commas and shouting case fixed. |
| **Completeness flags** | `missing_name`, `missing_company`, `missing_title` on kept rows, so enrichment gaps are a filter, not a surprise. |

## Strictness

| | `lenient` | `standard` (default) | `strict` |
|---|---|---|---|
| Invalid / missing email | reject | reject | reject |
| Exact + near duplicates | reject | reject | reject |
| Role accounts, known disposable | keep, flagged | **reject** | reject |
| Free mail | keep, flagged | keep, flagged | **reject** |
| Likely domain typo | keep, flagged + suggestion | keep, flagged + suggestion | **reject** |
| Missing name or company | keep, flagged | keep, flagged | **reject** |

Mix and match with `--keep-role-accounts`, `--drop-free-mail` and `--no-near-dedupe`. Dedupe is first-row-wins in file order — predictable, and the reject report shows you exactly which row won, so sort your list best-source-first if that matters.

## CLI reference

```text
leadscrub clean INPUT [--out-dir DIR] [--strictness lenient|standard|strict]
                      [--json] [--disposable-file PATH]
                      [--keep-role-accounts] [--drop-free-mail]
                      [--no-near-dedupe] [--max-reject-pct N]
```

- `--out-dir` — where `clean.csv`, `rejects.csv`, `summary.txt` go (default `leadscrub-out/`).
- `--json` — print the summary as JSON (counts, reject reasons, flags, detected columns, output paths) instead of text. Files are still written.
- `--disposable-file PATH` — extra disposable domains, one per line, `#` comments allowed; added to the bundled list. See `examples/extra-disposable-domains.txt`.
- `--max-reject-pct N` — exit `1` if more than N% of rows are rejected. A gate for scheduled imports: if a vendor's list suddenly goes 60% junk, the job fails loudly instead of importing quietly.
- Exit codes: `0` clean run, `1` reject gate tripped, `2` input/usage error.

## FAQ

**Is this an email verifier?**
No, and it doesn't claim to be. No DNS, no SMTP, no API, no network. It catches what's knowable from the file itself — syntax, duplicates, shared inboxes, known throwaways, typos, formatting. A syntactically perfect address can still bounce. Run this first, then spend verification credits only on what survives.

**Why not just use my verifier / sequencer's built-in cleaning?**
Often you should, for the live checks. This exists for the part they charge per row for, for lists you can't upload, and for the reject report: most tools tell you "312 invalid"; this tells you which lines, why, and which row each duplicate lost to.

**Two different people, same name, same company?**
Near-dedupe will drop the second one — that's the known false positive, which is why the reject cites the surviving line and `--no-near-dedupe` exists. Check `rejects.csv` before you trust any dedupe, including this one.

**Will it fix `gmial.com` for me?**
It suggests, in `suggested_email`; it never rewrites an address. Auto-"correcting" an email can mail a stranger who happens to own the corrected inbox.

**How complete is the disposable list?**
Deliberately small — a handful of well-known providers, in plain sight in `src/leadscrub/domains.py`. Disposable providers rotate domains faster than a repo can track; a big stale list would be false confidence. Keep your own with `--disposable-file`.

**Name casing got someone wrong.**
Likely, eventually — it's a heuristic, not a name database. Deliberate mixed case is preserved, but unusual capitalisation in all-caps source data can't be recovered. PRs with real cases welcome (invented examples, please).

**Does it handle Excel files?**
Export to CSV first. Stdlib-only is a feature: nothing to install, nothing to audit but this repo.

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

There's also a bundled Agent Skill at `skills/leadscrub/SKILL.md`, so a coding/agent assistant can run the tool and brief you from its JSON instead of eyeballing your CSV.

## Roadmap

Ideas, not promises: multi-file merge with per-file provenance and cross-list dedupe; suppression-list input (existing customers, unsubscribes, competitors) as a first-class reject reason; title/seniority normalisation; company-domain consistency checks (same company, three domains); a `--columns` mapping override for headers detection can't guess.

## License

MIT — see [LICENSE](LICENSE).
