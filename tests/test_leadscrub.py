import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from leadscrub.cli import main
from leadscrub.core import (Config, LeadscrubError, clean_file, clean_rows,
                            detect_columns)
from leadscrub.domains import is_role_account, load_disposable_file, suggest_domain
from leadscrub.normalise import (canonical_email, normalise_company,
                                 normalise_name, valid_email_syntax)

HEADERS = ["First Name", "Last Name", "Work Email", "Company Name", "Job Title"]


def run(rows, config=None, headers=HEADERS):
    numbered = [(i + 2, dict(zip(headers, r))) for i, r in enumerate(rows)]
    return clean_rows(headers, numbered, config or Config(), source="t.csv")


def row(email, first="Ada", last="Lovelace", company="Acme Inc", title="CTO"):
    return [first, last, email, company, title]


class TestNormalise(unittest.TestCase):
    def test_valid_syntax(self):
        self.assertIsNone(valid_email_syntax("ada.lovelace+tag@sub.acme.co.uk"))

    def test_invalid_syntax_reasons(self):
        for bad in ["", "no-at-sign", "a@@b.com", "a..b@acme.com",
                    ".a@acme.com", "a@acme", "a@acme.c", "a b@acme.com",
                    "a@-acme.com"]:
            self.assertIsNotNone(valid_email_syntax(bad), bad)

    def test_gmail_canonical_folding_only(self):
        self.assertEqual(canonical_email("Mike.Jones+news@googlemail.com"),
                         "mikejones@gmail.com")
        self.assertEqual(canonical_email("Mike.Jones+news@acme.com"),
                         "mike.jones+news@acme.com")

    def test_name_casing(self):
        self.assertEqual(normalise_name("JOHN"), "John")
        self.assertEqual(normalise_name("mary-jane"), "Mary-Jane")
        self.assertEqual(normalise_name("o\'brien"), "O\'Brien")
        self.assertEqual(normalise_name("MCDONALD"), "McDonald")
        self.assertEqual(normalise_name("DeShawn"), "DeShawn")

    def test_company_suffixes(self):
        self.assertEqual(normalise_company("WIDGETS, INCORPORATED"), "Widgets Inc")
        self.assertEqual(normalise_company("Globex gmbh"), "Globex GmbH")
        self.assertEqual(normalise_company("Brightpath Pvt. Ltd."), "Brightpath Pvt Ltd")
        self.assertEqual(normalise_company("Analytical Engines Limited"),
                         "Analytical Engines Ltd")
        self.assertEqual(normalise_company("Initech l.l.c."), "Initech LLC")


class TestDomains(unittest.TestCase):
    def test_role_accounts(self):
        for local in ["info", "sales-team", "no_reply", "support", "HR"]:
            self.assertTrue(is_role_account(local), local)
        for local in ["ada", "john.smith", "salesforce.admin2"]:
            self.assertFalse(is_role_account(local), local)

    def test_typo_suggestion_only_wellknown(self):
        self.assertEqual(suggest_domain("gmial.com"), "gmail.com")
        self.assertIsNone(suggest_domain("gmail.com"))
        self.assertIsNone(suggest_domain("acmee.com"))  # never guess a company

    def test_disposable_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "d.txt"
            p.write_text("# mine\nTemp-Mail.example\n@throw.example\n\n")
            self.assertEqual(load_disposable_file(p),
                             {"temp-mail.example", "throw.example"})


class TestPipeline(unittest.TestCase):
    def test_column_variants(self):
        cols = detect_columns(["E-mail Address", "Given Name", "Surname",
                               "Organisation", "Position"])
        self.assertEqual(cols["email"], "E-mail Address")
        self.assertEqual(cols["first_name"], "Given Name")
        self.assertEqual(cols["company"], "Organisation")
        self.assertEqual(cols["title"], "Position")

    def test_missing_email_column_errors_with_headers(self):
        with self.assertRaises(LeadscrubError) as cm:
            clean_rows(["Name", "Phone"], [], Config())
        self.assertIn("Phone", str(cm.exception))

    def test_full_name_split(self):
        r = run([["Ada Lovelace", "ada@acme.com"]],
                headers=["Contact Name", "Email"])
        self.assertEqual(r.clean[0]["first_name"], "Ada")
        self.assertEqual(r.clean[0]["last_name"], "Lovelace")

    def test_exact_and_near_dedupe_first_wins(self):
        r = run([row("ada@acme.com"), row("ADA@acme.com"),
                 row("a.lovelace@acme.com")])
        self.assertEqual(len(r.clean), 1)
        self.assertEqual([x["reason"] for x in r.rejects],
                         ["duplicate_email", "duplicate_person"])
        self.assertIn("line 2", r.rejects[1]["detail"])

    def test_same_name_different_domain_kept(self):
        r = run([row("ada@acme.com"), row("ada@other.com")])
        self.assertEqual(len(r.clean), 2)

    def test_no_near_dedupe(self):
        r = run([row("ada@acme.com"), row("a.lovelace@acme.com")],
                Config(near_dedupe=False))
        self.assertEqual(len(r.clean), 2)

    def test_standard_rejects_role_and_disposable_keeps_free(self):
        r = run([row("info@acme.com"), row("x@mailinator.com", first="T"),
                 row("ada@gmail.com", first="Grace")])
        self.assertEqual({x["reason"] for x in r.rejects},
                         {"role_account", "disposable_domain"})
        self.assertIn("free_mail", r.clean[0]["flags"])

    def test_lenient_keeps_flagged(self):
        r = run([row("info@acme.com"), row("x@mailinator.com", first="T")],
                Config(strictness="lenient"))
        self.assertEqual(len(r.clean), 2)
        self.assertEqual(r.rejects, [])

    def test_strict_rejects_free_typo_incomplete(self):
        r = run([row("ada@gmail.com"), row("g@gmial.com", first="Grace"),
                 row("x@acme.com", first="", last="")],
                Config(strictness="strict"))
        self.assertEqual([x["reason"] for x in r.rejects],
                         ["free_mail", "possible_domain_typo", "incomplete_record"])

    def test_typo_suggested_never_applied(self):
        r = run([row("ada@gmial.com")])
        self.assertEqual(r.clean[0]["email"], "ada@gmial.com")
        self.assertEqual(r.clean[0]["suggested_email"], "ada@gmail.com")

    def test_keep_role_and_drop_free_flags(self):
        r = run([row("info@acme.com"), row("ada@gmail.com", first="G")],
                Config(keep_role_accounts=True, drop_free_mail=True))
        self.assertEqual(len(r.clean), 1)
        self.assertEqual(r.rejects[0]["reason"], "free_mail")

    def test_extra_columns_preserved_and_summary_counts(self):
        r = run([row("ada@acme.com") + ["webinar"], row("bad") + ["x"]],
                headers=HEADERS + ["Source"])
        self.assertEqual(r.clean[0]["Source"], "webinar")
        s = r.summary()
        self.assertEqual((s["rows_in"], s["clean"], s["rejected"]), (2, 1, 1))
        self.assertEqual(s["reject_reasons"], {"invalid_email_syntax": 1})

    def test_blank_rows_skipped(self):
        r = run([row("ada@acme.com"), ["", "", "", "", ""]])
        self.assertEqual((r.total_rows, r.blank_rows), (1, 1))

    def test_semicolon_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "l.csv"
            p.write_text("Email;First Name;Company\nada@acme.com;ADA;Acme Inc\n")
            r = clean_file(p, Config())
            self.assertEqual(r.clean[0]["first_name"], "Ada")


class TestCli(unittest.TestCase):
    def test_cli_writes_outputs_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "l.csv"
            src.write_text("Email,First Name,Company\nada@acme.com,ADA,Acme Inc\n"
                           "info@acme.com,,Acme Inc\n")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["clean", str(src), "--out-dir", f"{d}/out", "--json"])
            self.assertEqual(code, 0)
            summary = json.loads(out.getvalue())
            self.assertEqual(summary["clean"], 1)
            with open(f"{d}/out/rejects.csv", newline="") as fh:
                rejects = list(csv.DictReader(fh))
            self.assertEqual(rejects[0]["reason"], "role_account")
            self.assertTrue(Path(f"{d}/out/summary.txt").is_file())

    def test_cli_reject_gate_and_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "l.csv"
            src.write_text("Email\nbad\nada@acme.com\n")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(["clean", str(src), "--out-dir", f"{d}/o",
                                       "--max-reject-pct", "10"]), 1)
                self.assertEqual(main(["clean", f"{d}/nope.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
