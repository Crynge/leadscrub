"""Bundled domain / local-part knowledge.

Deliberately small and honest. These lists are a starting point, not a
maintained blocklist service: disposable providers rotate domains faster
than any repo can track them. Extend the disposable list at runtime with
``--disposable-file`` (one domain per line) rather than trusting this file
to be complete.
"""
from __future__ import annotations

import difflib
from pathlib import Path

# A small set of well-known disposable / throwaway providers. NOT exhaustive.
DISPOSABLE_DOMAINS = frozenset({
    "10minutemail.com", "dispostable.com", "emailondeck.com",
    "fakeinbox.com", "getnada.com", "guerrillamail.com",
    "guerrillamailblock.com", "maildrop.cc", "mailinator.com",
    "mohmal.com", "sharklasers.com", "temp-mail.org", "tempmail.com",
    "throwawaymail.com", "trashmail.com", "yopmail.com",
})

FREE_MAIL_DOMAINS = frozenset({
    "aol.com", "fastmail.com", "gmail.com", "googlemail.com", "gmx.com",
    "gmx.de", "hotmail.co.uk", "hotmail.com", "icloud.com", "live.com",
    "mail.com", "me.com", "msn.com", "outlook.com", "proton.me",
    "protonmail.com", "rediffmail.com", "yahoo.co.in", "yahoo.co.uk",
    "yahoo.com", "yandex.com", "zoho.com",
})

# Local parts that reach a shared inbox, not a person. Matched after
# removing separators, so "no-reply", "no_reply" and "noreply" all hit.
ROLE_LOCAL_PARTS = frozenset({
    "abuse", "admin", "administrator", "billing", "careers", "contact",
    "customerservice", "donotreply", "enquiries", "general", "hello",
    "help", "hr", "info", "inquiries", "jobs", "legal", "mail",
    "marketing", "newsletter", "noreply", "office", "orders",
    "postmaster", "press", "privacy", "recruiting", "sales", "security",
    "service", "support", "team", "webmaster",
})

# Explicit, frequently seen misspellings. The difflib fallback below only
# ever suggests well-known free-mail domains, never a guessed company domain.
COMMON_DOMAIN_TYPOS = {
    "gamil.com": "gmail.com", "gmai.com": "gmail.com",
    "gmail.co": "gmail.com", "gmail.con": "gmail.com",
    "gmial.com": "gmail.com", "gmaill.com": "gmail.com",
    "gnail.com": "gmail.com", "hotmial.com": "hotmail.com",
    "hotmai.com": "hotmail.com", "iclod.com": "icloud.com",
    "outlok.com": "outlook.com", "outloo.com": "outlook.com",
    "yaho.com": "yahoo.com", "yahooo.com": "yahoo.com",
    "yhaoo.com": "yahoo.com",
}


def load_disposable_file(path: str | Path) -> set[str]:
    """Read extra disposable domains: one per line, ``#`` comments allowed."""
    domains: set[str] = set()
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = raw.split("#", 1)[0].strip().lower().strip(".")
        if line:
            # Tolerate "@domain.com" and "https://domain.com/" pastes.
            line = line.removeprefix("@")
            line = line.split("://", 1)[-1].split("/", 1)[0]
            domains.add(line)
    return domains


def is_role_account(local_part: str) -> bool:
    base = local_part.lower().split("+", 1)[0]
    squashed = "".join(ch for ch in base if ch.isalnum())
    if squashed in ROLE_LOCAL_PARTS:
        return True
    # "sales-team", "info.uk", "support_eu" are still shared inboxes.
    tokens = [t for t in _split_local(base) if t]
    return bool(tokens) and tokens[0] in ROLE_LOCAL_PARTS and len(tokens) > 1 \
        and tokens[0] in {"sales", "info", "support", "contact", "hello",
                          "team", "admin", "office", "careers", "jobs"}


def _split_local(base: str) -> list[str]:
    out, cur = [], ""
    for ch in base:
        if ch.isalnum():
            cur += ch
        else:
            out.append(cur)
            cur = ""
    out.append(cur)
    return out


def suggest_domain(domain: str) -> str | None:
    """Suggest a correction for a likely-typo'd well-known domain, else None.

    Only free-mail domains are ever suggested: guessing that ``acmee.com``
    "meant" ``acme.com`` would be inventing a company, so we don't.
    """
    domain = domain.lower()
    if domain in FREE_MAIL_DOMAINS:
        return None
    if domain in COMMON_DOMAIN_TYPOS:
        return COMMON_DOMAIN_TYPOS[domain]
    matches = difflib.get_close_matches(
        domain, sorted(FREE_MAIL_DOMAINS), n=1, cutoff=0.86)
    return matches[0] if matches else None
