"""Name, company and email normalisation. Pure functions, no I/O."""
from __future__ import annotations

import re
import unicodedata

_LOCAL_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+$")
_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$")
_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di",
              "da", "dos", "das", "le", "la", "bin", "al"}

# Longest-first so "pvt ltd" wins over "ltd".
_SUFFIXES = [
    (r"private\s+limited|pvt\.?\s*ltd\.?|pvt\.?\s*limited", "Pvt Ltd"),
    (r"public\s+limited\s+company|plc\.?", "Plc"),
    (r"incorporated|inc\.?", "Inc"),
    (r"limited\s+liability\s+company|l\.?l\.?c\.?", "LLC"),
    (r"pty\.?\s*ltd\.?|pty\.?", "Pty Ltd"),
    (r"limited|ltd\.?", "Ltd"),
    (r"corporation|corp\.?", "Corp"),
    (r"company|co\.?", "Co"),
    (r"gmbh", "GmbH"),
    (r"s\.?a\.?r\.?l\.?", "SARL"),
    (r"s\.?a\.?s\.?", "SAS"),
    (r"b\.?v\.?", "BV"),
    (r"n\.?v\.?", "NV"),
    (r"a\.?g\.?", "AG"),
    (r"llp\.?", "LLP"),
    (r"lp\.?", "LP"),
]


def collapse(text: str) -> str:
    return " ".join((text or "").split())


def valid_email_syntax(email: str) -> str | None:
    """Return None if syntax looks sane, else a short reason.

    This is syntax checking only. It cannot tell you a mailbox exists,
    accepts mail, or belongs to the named person — that needs a live
    verification service, which this tool deliberately is not.
    """
    email = (email or "").strip()
    if not email:
        return "email is empty"
    if len(email) > 254:
        return "email is longer than 254 characters"
    if any(ch.isspace() for ch in email):
        return "email contains whitespace"
    if email.count("@") != 1:
        return "email must contain exactly one @"
    local, domain = email.split("@")
    if not local or len(local) > 64:
        return "local part is empty or longer than 64 characters"
    if not _LOCAL_RE.match(local):
        return "local part contains invalid characters"
    if local.startswith(".") or local.endswith(".") or ".." in local:
        return "local part has a leading, trailing or doubled dot"
    labels = domain.split(".")
    if len(labels) < 2:
        return "domain has no dot / TLD"
    if any(not _LABEL_RE.match(label) for label in labels):
        return "domain contains an invalid label"
    if len(labels[-1]) < 2 or not labels[-1].isalpha():
        return "TLD is not at least two letters"
    return None


def canonical_email(email: str) -> str:
    """Key for exact dedupe: lowercased, plus Gmail dot/tag folding.

    Gmail ignores dots and ``+tags`` in the local part, so
    ``mike.jones+news@gmail.com`` and ``mikejones@gmail.com`` are one inbox.
    Other providers get no such assumption.
    """
    email = email.strip().lower()
    if "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def _case_word(word: str) -> str:
    if not word:
        return word
    # Hyphenated and apostrophe names: case each piece.
    for sep in ("-", "'"):
        if sep in word:
            pieces = word.split(sep)
            if sep == "'" and pieces[0].lower() in {"o", "d", "l"}:
                return pieces[0].capitalize() + "'" + "'".join(
                    _case_word(p) for p in pieces[1:])
            return sep.join(_case_word(p) for p in pieces)
    low = word.lower()
    if low.startswith("mc") and len(low) > 2:
        return "Mc" + low[2:].capitalize()
    if low.startswith("mac") and len(low) > 4 and low not in {"mace", "macy"}:
        # Only for shouting/whispering input; "Macias" typed normally is kept.
        if word.isupper() or word.islower():
            return "Mac" + low[3:].capitalize()
    return low[:1].upper() + low[1:]


def normalise_name(name: str) -> str:
    """'MARY-JANE' -> 'Mary-Jane', \"o'brien\" -> \"O'Brien\", 'MCDONALD' -> 'McDonald'.

    A heuristic, not a name database: unusual capitalisation a person
    chose for themselves (``eBay``-style) will be flattened. Mixed-case
    words that already look deliberate are left alone.
    """
    words = collapse(name).split(" ")
    out = []
    for i, word in enumerate(words):
        if not word:
            continue
        if i > 0 and word.lower() in _PARTICLES:
            out.append(word.lower())
        elif not word.isupper() and not word.islower() and \
                word[:1].isupper() and any(c.isupper() for c in word[1:]):
            out.append(word)  # e.g. DeShawn, McLeod — already deliberate
        else:
            out.append(_case_word(word))
    return " ".join(out)


def split_full_name(full: str) -> tuple[str, str]:
    parts = collapse(full).split(" ")
    if not parts or not parts[0]:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def normalise_company(company: str) -> str:
    """'ACME, INCORPORATED' -> 'Acme Inc'; 'Globex gmbh' -> 'Globex GmbH'."""
    text = collapse(company).strip(" ,")
    if not text:
        return ""
    suffix = ""
    for pattern, canonical in _SUFFIXES:
        m = re.search(rf"[\s,]+(?:{pattern})\.?$", text, re.IGNORECASE)
        if m:
            suffix = canonical
            text = text[:m.start()].strip(" ,")
            break
    if text.isupper() or text.islower():
        # Title-case shouting/whispering names, but keep short acronyms
        # only when the whole name was not shouting — we can't know, so
        # "IBM" alone stays "IBM" (single short all-caps word).
        words = text.split(" ")
        if len(words) == 1 and text.isupper() and len(text) <= 4:
            pass
        else:
            text = " ".join(
                w if w in {"&", "and"} else _case_word(w) if w.isalpha()
                else w.capitalize() for w in words)
            text = text.replace(" And ", " and ")
    return f"{text} {suffix}".strip()


def fold_key(text: str) -> str:
    """Accent/case/punctuation-insensitive key for near-dedupe."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    asciiish = "".join(c for c in decomposed if not unicodedata.combining(c))
    return "".join(c for c in asciiish.lower() if c.isalnum())
