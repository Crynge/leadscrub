"""Command line: leadscrub clean leads.csv --out-dir out/"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (STRICTNESS, Config, LeadscrubError, clean_file,
                   render_summary, write_outputs)
from .domains import DISPOSABLE_DOMAINS, load_disposable_file


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="leadscrub",
        description="Clean a lead list CSV offline: dedupe, email syntax / "
                    "role-account / disposable-domain flags, name and "
                    "company normalisation, clean.csv + rejects.csv + "
                    "summary. Syntax and heuristics only — no mailbox "
                    "verification, no API, no network.")
    p.add_argument("--version", action="version",
                   version=f"leadscrub {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("clean", help="clean one lead list CSV")
    c.add_argument("input", help="lead list CSV (comma/semicolon/tab)")
    c.add_argument("--out-dir", default="leadscrub-out",
                   help="directory for clean.csv, rejects.csv, summary.txt "
                        "(default: leadscrub-out)")
    c.add_argument("--strictness", choices=STRICTNESS, default="standard",
                   help="lenient: reject only invalid/missing/duplicate; "
                        "standard (default): also role accounts and known "
                        "disposable domains; strict: also free mail, "
                        "likely domain typos, missing name/company")
    c.add_argument("--json", action="store_true",
                   help="print the summary as JSON instead of text")
    c.add_argument("--disposable-file", metavar="PATH",
                   help="extra disposable domains, one per line "
                        "(# comments allowed); added to the small bundled list")
    c.add_argument("--keep-role-accounts", action="store_true",
                   help="keep info@/sales@/support@ etc., flagged")
    c.add_argument("--drop-free-mail", action="store_true",
                   help="reject gmail/yahoo/outlook etc. even outside strict mode")
    c.add_argument("--no-near-dedupe", action="store_true",
                   help="disable same-name-plus-domain dedupe "
                        "(exact email dedupe still runs)")
    c.add_argument("--max-reject-pct", type=float, metavar="N",
                   help="exit 1 if more than N%% of rows are rejected "
                        "(a gate for scheduled/CI list checks)")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    disposable = set(DISPOSABLE_DOMAINS)
    try:
        if args.disposable_file:
            disposable |= load_disposable_file(args.disposable_file)
        if not Path(args.input).is_file():
            raise LeadscrubError(f"input file not found: {args.input}")
        config = Config(
            strictness=args.strictness,
            disposable_domains=frozenset(disposable),
            keep_role_accounts=args.keep_role_accounts,
            drop_free_mail=args.drop_free_mail,
            near_dedupe=not args.no_near_dedupe)
        result = clean_file(args.input, config)
        paths = write_outputs(result, args.out_dir)
    except (LeadscrubError, OSError) as exc:
        print(f"leadscrub: error: {exc}", file=sys.stderr)
        return 2
    summary = result.summary()
    if args.json:
        summary["outputs"] = {k: str(v) for k, v in paths.items()}
        print(json.dumps(summary, indent=2))
    else:
        print(render_summary(summary), end="")
        print(f"\nWrote {paths['clean']}, {paths['rejects']}, {paths['summary']}")
    if args.max_reject_pct is not None and summary["rows_in"]:
        reject_pct = 100 * summary["rejected"] / summary["rows_in"]
        if reject_pct > args.max_reject_pct:
            print(f"leadscrub: {reject_pct:.1f}% rejected, over the "
                  f"{args.max_reject_pct}% limit", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
