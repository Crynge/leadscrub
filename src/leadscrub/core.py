"""CSV ingestion, column detection and the cleaning pipeline."""
from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .domains import (DISPOSABLE_DOMAINS, FREE_MAIL_DOMAINS,
                      is_role_account, suggest_domain)
from .normalise import (canonical_email, collapse, fold_key,
                        normalise_company, normalise_name, split_full_name,
                        valid_email_syntax)

STRICTNESS = ("lenient", "standard", "strict")

# Header variants, compared after lowercasing and dropping non-alphanumerics
# (so "E-mail Address", "email_address" and "EmailAddress" are one thing).
COLUMN_VARIANTS: dict[str, tuple[str, ...]] = {
    "email": ("email", "emailaddress", "workemail", "businessemail",
              "contactemail", "personemail", "mail", "emailid"),
    "first_name": ("firstname", "first", "givenname", "fname", "forename"),
    "last_name": ("lastname", "last", "surname", "familyname", "lname"),
    "full_name": ("fullname", "name", "contactname", "personname", "leadname"),
    "company": ("company", "companyname", "account", "accountname",
                "organisation", "organization", "org", "employer",
                "business", "businessname"),
    "title": ("jobtitle", "title", "role", "position", "jobrole",
              "currenttitle", "designation"),
}

OUTPUT_FIELDS = ["email", "first_name", "last_name", "full_name", "company",
                 "title", "domain", "flags", "suggested_email", "source_line"]
REJECT_FIELDS = ["source_line", "email", "first_name", "last_name",
                 "company", "title", "reason", "detail", "flags",
                 "suggested_email"]


class LeadscrubError(Exception):
    pass


@dataclass
class Config:
    strictness: str = "standard"
    disposable_domains: frozenset[str] = DISPOSABLE_DOMAINS
    keep_role_accounts: bool = False
    drop_free_mail: bool = False
    near_dedupe: bool = True

    def __post_init__(self):
        if self.strictness not in STRICTNESS:
            raise LeadscrubError(
                f"strictness must be one of {', '.join(STRICTNESS)}")


@dataclass
class Result:
    clean: list[dict] = field(default_factory=list)
    rejects: list[dict] = field(default_factory=list)
    total_rows: int = 0
    blank_rows: int = 0
    columns_detected: dict = field(default_factory=dict)
    extra_columns: list[str] = field(default_factory=list)
    source: str = ""
    strictness: str = "standard"

    def summary(self) -> dict:
        reasons = Counter(r["reason"] for r in self.rejects)
        flags = Counter()
        for row in self.clean:
            flags.update(f for f in row["flags"].split(";") if f)
        kept = len(self.clean)
        return {
            "source": self.source,
            "strictness": self.strictness,
            "rows_in": self.total_rows,
            "blank_rows_skipped": self.blank_rows,
            "clean": kept,
            "rejected": len(self.rejects),
            "kept_pct": round(100 * kept / self.total_rows, 1)
            if self.total_rows else 0.0,
            "reject_reasons": dict(sorted(reasons.items())),
            "flags_on_clean_rows": dict(sorted(flags.items())),
            "columns_detected": self.columns_detected,
            "extra_columns_preserved": self.extra_columns,
            "note": ("Syntax and heuristics only, fully offline. "
                     "leadscrub does not verify that a mailbox exists "
                     "or accepts mail."),
        }


def _header_key(header: str) -> str:
    return "".join(c for c in (header or "").lower() if c.isalnum())


def detect_columns(headers: list[str]) -> dict[str, str]:
    by_key = {}
    for h in headers:
        by_key.setdefault(_header_key(h), h)
    found = {}
    for field_name, variants in COLUMN_VARIANTS.items():
        for variant in variants:
            if variant in by_key and by_key[variant] not in found.values():
                found[field_name] = by_key[variant]
                break
    return found


def read_csv(path: str | Path) -> tuple[list[str], list[tuple[int, dict]]]:
    raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    else:  # pragma: no cover - cp1252 rarely fails
        text = raw.decode("utf-8", errors="replace")
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise LeadscrubError(f"{path}: no header row found")
    headers = [h.strip() for h in reader.fieldnames if h and h.strip()]
    rows = []
    for row in reader:
        clean_row = {(k.strip() if k else k): (v or "")
                     for k, v in row.items() if k and k.strip()}
        rows.append((reader.line_num, clean_row))
    return headers, rows


def clean_rows(headers, rows, config: Config, source: str = "") -> Result:
    cols = detect_columns(headers)
    if "email" not in cols:
        raise LeadscrubError(
            "no email column found. Headers seen: "
            + ", ".join(headers)
            + ". Rename the email column to something like 'email' or "
              "'Work Email' and re-run.")
    used = set(cols.values())
    extras = [h for h in headers if h not in used]
    result = Result(columns_detected=cols, extra_columns=extras,
                     source=source, strictness=config.strictness)
    seen_email: dict[str, int] = {}
    seen_person: dict[tuple[str, str], int] = {}
    strict = config.strictness == "strict"
    lenient = config.strictness == "lenient"

    def get(row, name):
        return collapse(row.get(cols[name], "")) if name in cols else ""

    for line, row in rows:
        if not any((v or "").strip() for v in row.values()):
            result.blank_rows += 1
            continue
        result.total_rows += 1
        email = get(row, "email").strip(" <>").lower()
        first, last = get(row, "first_name"), get(row, "last_name")
        if not first and not last and "full_name" in cols:
            first, last = split_full_name(get(row, "full_name"))
        first, last = normalise_name(first), normalise_name(last)
        company = normalise_company(get(row, "company"))
        title = get(row, "title")
        flags: list[str] = []
        suggested = ""

        def reject(reason, detail):
            result.rejects.append({
                "source_line": line, "email": email, "first_name": first,
                "last_name": last, "company": company, "title": title,
                "reason": reason, "detail": detail,
                "flags": ";".join(flags), "suggested_email": suggested})

        syntax = valid_email_syntax(email)
        if syntax:
            reject("missing_email" if not email else "invalid_email_syntax",
                   syntax)
            continue
        local, domain = email.split("@", 1)
        typo = suggest_domain(domain)
        if typo:
            flags.append("possible_domain_typo")
            suggested = f"{local}@{typo}"
        if domain in FREE_MAIL_DOMAINS:
            flags.append("free_mail")
        if domain in config.disposable_domains:
            flags.append("disposable_domain")
        if is_role_account(local):
            flags.append("role_account")
        if not first and not last:
            flags.append("missing_name")
        if not company:
            flags.append("missing_company")
        if not title:
            flags.append("missing_title")

        # Hard rejects first, in an order a human would explain them.
        if "disposable_domain" in flags and not lenient:
            reject("disposable_domain",
                   f"{domain} is a known disposable/throwaway provider")
            continue
        if "role_account" in flags and not lenient \
                and not config.keep_role_accounts:
            reject("role_account",
                   f"{local}@ is a shared inbox, not a person "
                   "(--keep-role-accounts to keep)")
            continue
        if "possible_domain_typo" in flags and strict:
            reject("possible_domain_typo",
                   f"{domain} looks like a typo for {typo}; not "
                   "auto-corrected — confirm before mailing")
            continue
        if "free_mail" in flags and (strict or config.drop_free_mail):
            reject("free_mail",
                   f"{domain} is a consumer mailbox, not a company domain")
            continue
        if strict and ("missing_name" in flags or "missing_company" in flags):
            missing = [f for f in ("missing_name", "missing_company")
                       if f in flags]
            reject("incomplete_record",
                   "strict mode requires a name and a company; missing: "
                   + ", ".join(m.replace("missing_", "") for m in missing))
            continue

        canon = canonical_email(email)
        if canon in seen_email:
            reject("duplicate_email",
                   f"same inbox as line {seen_email[canon]}"
                   + (f" (canonical: {canon})" if canon != email else ""))
            continue
        person_key = None
        if config.near_dedupe and (first or last):
            person_key = (fold_key(f"{first}{last}"), domain)
            if person_key in seen_person:
                reject("duplicate_person",
                       f"same name + domain as line "
                       f"{seen_person[person_key]} "
                       "(--no-near-dedupe to keep both)")
                continue
        seen_email[canon] = line
        if person_key:
            seen_person[person_key] = line

        out = {
            "email": email, "first_name": first, "last_name": last,
            "full_name": collapse(f"{first} {last}"), "company": company,
            "title": title, "domain": domain, "flags": ";".join(flags),
            "suggested_email": suggested, "source_line": line,
        }
        for extra in extras:
            key = extra if extra not in out else f"source_{extra}"
            out[key] = collapse(row.get(extra, ""))
        result.clean.append(out)
    return result


def clean_file(path: str | Path, config: Config) -> Result:
    headers, rows = read_csv(path)
    return clean_rows(headers, rows, config, source=Path(path).name)


def render_summary(summary: dict) -> str:
    lines = [
        "leadscrub summary",
        "=================",
        f"Source:     {summary['source']}  "
        f"(strictness: {summary['strictness']})",
        f"Rows in:    {summary['rows_in']}"
        + (f"  (+{summary['blank_rows_skipped']} blank skipped)"
           if summary["blank_rows_skipped"] else ""),
        f"Clean:      {summary['clean']} ({summary['kept_pct']}%)",
        f"Rejected:   {summary['rejected']}",
    ]
    if summary["reject_reasons"]:
        lines.append("")
        lines.append("Why rows were rejected (see rejects.csv for every row):")
        for reason, n in sorted(summary["reject_reasons"].items(),
                                key=lambda kv: -kv[1]):
            lines.append(f"  {n:>5}  {reason}")
    if summary["flags_on_clean_rows"]:
        lines.append("")
        lines.append("Flags on rows that were kept (flags column in clean.csv):")
        for flag, n in sorted(summary["flags_on_clean_rows"].items(),
                              key=lambda kv: -kv[1]):
            lines.append(f"  {n:>5}  {flag}")
    lines += ["", "Syntax and heuristics only, fully offline — leadscrub does "
                  "not verify that a mailbox exists or accepts mail. "
                  "Typo suggestions are never applied automatically."]
    return "\n".join(lines) + "\n"


def write_outputs(result: Result, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    extra_keys = []
    for row in result.clean:
        for key in row:
            if key not in OUTPUT_FIELDS and key not in extra_keys:
                extra_keys.append(key)
    paths = {}
    paths["clean"] = out / "clean.csv"
    with paths["clean"].open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OUTPUT_FIELDS + extra_keys,
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(result.clean)
    paths["rejects"] = out / "rejects.csv"
    with paths["rejects"].open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=REJECT_FIELDS,
                           extrasaction="ignore")
        w.writeheader()
        w.writerows(result.rejects)
    paths["summary"] = out / "summary.txt"
    paths["summary"].write_text(render_summary(result.summary()),
                                encoding="utf-8")
    return paths
