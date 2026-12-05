import csv
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from pypdf import PdfWriter
from canadian_tax.case import init
from canadian_tax.extract_slips import explicit_values, extract
from canadian_tax.inventory import index
from canadian_tax.reconcile_slips import reconcile
from canadian_tax.storage import read_json, write_json


DEMO = Path(__file__).resolve().parents[1] / "examples" / "first-return"


class RecordsTest(unittest.TestCase):
    def test_decimal_commas_and_personal_identifiers(self):
        suggested = explicit_values("T4\nCase 14: 1200,50\nBox 22: 1,123.50\nBox 12: 000000000\nBox 54: 000001")
        self.assertEqual(suggested["boxes"], {"14": "1200.50", "22": "1123.50"})

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.case = Path(self.temp.name).resolve() / "training"
        init(Namespace(case=self.case, years=[2024, 2025]))
        self.args = Namespace(case=self.case, year=2025)
        self.year = self.case / "years" / "2025"
        shutil.copytree(DEMO / "2025", self.year, dirs_exist_ok=True)
        self.inputs = self.year / "inputs"
        self.decisions = self.year / "slip-confirmations.json"

    def prepare(self):
        index(self.args)
        extract(self.args)
        return reconcile(self.args)

    def test_accepts_real_pdf_fields_and_prefers_verified_amendment(self):
        shutil.copyfile(next(self.inputs.glob("*original*")), self.inputs / "duplicate.pdf")
        self.assertEqual(self.prepare(), {"verified_slips": 1, "review_items": 0})
        proposals = read_json(self.year / "slip-proposals.json")["candidates"]
        self.assertEqual(len(proposals), 2)
        amended = next(p for p in proposals if "amended" in p["path"])
        self.assertEqual(amended["suggested"]["boxes"]["14"], "42000.00")
        self.assertEqual(amended["suggested"]["issuer"], "Imaginary Rain Gauge Cooperative")
        effective = read_json(self.year / "slips.json")
        self.assertEqual(effective[0]["boxes"]["14"], "42000.00")
        self.assertEqual(effective[0]["evidence_ids"], [amended["evidence_id"]])
        self.assertEqual(effective[0]["source_locations"][0]["locator"], "page:1")
        self.assertEqual(len(read_json(self.year / "slip-history.json")["rain-gauge-payroll"]), 2)
        self.prepare()
        self.assertEqual(read_json(self.year / "slips.json"), effective)
        self.assertEqual(len(read_json(self.year / "evidence-history.json")), 1)

    def test_missing_review_never_promotes_an_extraction(self):
        self.decisions.unlink()
        self.assertEqual(self.prepare(), {"verified_slips": 0, "review_items": 2})

    def test_accepts_separate_slips_even_with_same_issuer(self):
        decisions = read_json(self.decisions)
        original = decisions["documents"][0]["slips"][0]
        original["slip_key"] = "other-job"
        write_json(self.decisions, decisions)
        self.assertEqual(self.prepare(), {"verified_slips": 2, "review_items": 0})

    def test_conflict_needs_review(self):
        decisions = read_json(self.decisions)
        replacement = decisions["documents"][1]["slips"][0]
        replacement.update(revision=0, document_status="original")
        write_json(self.decisions, decisions)
        self.assertEqual(self.prepare(), {"verified_slips": 0, "review_items": 1})
        self.assertEqual(read_json(self.year / "record-issues.json")[0]["kind"], "conflicting-slips")

    def test_cancellation_removes_prior_version(self):
        decisions = read_json(self.decisions)
        decisions["documents"][1]["slips"][0].update(document_status="cancelled", boxes={})
        write_json(self.decisions, decisions)
        self.assertEqual(self.prepare(), {"verified_slips": 0, "review_items": 0})
        self.assertEqual(read_json(self.year / "slip-history.json")["rain-gauge-payroll"][-1]["document_status"], "cancelled")

    def test_csv_range_uses_rows_instead_of_export_filename(self):
        path = self.inputs / "test-2020-01-01-2025-12-31.csv"
        path.write_text("time,amount\n2025-08-22 09:30:00,1\n2025-08-20 00:00:01,2\nunknown,1\n")
        self.prepare()
        with (self.year / "evidence.csv").open(newline="", encoding="utf-8") as f:
            row = next(r for r in csv.DictReader(f) if r["format"] == "csv")
        self.assertEqual((row["observed_from"], row["observed_to"]), ("2025-08-20", "2025-08-22"))
        self.assertEqual(row["claimed_from"], "2020-01-01")
        self.assertIn("1 undated", row["coverage_note"])
        self.assertEqual(row["rows"], "3")
        self.assertEqual(len(read_json(self.year / "record-issues.json")), 1)

    def test_changed_source_rejects_stale_verifications(self):
        self.prepare()
        next(self.inputs.glob("*amended*")).write_bytes(b"changed bytes")
        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            reconcile(self.args)
        self.assertEqual(read_json(self.year / "slips.json"), [])
        index(self.args)
        self.assertEqual(len(read_json(self.year / "evidence-history.json")), 2)
        with self.assertRaisesRegex(ValueError, "extract-slips"):
            reconcile(self.args)

    def test_unreadable_page_stays_open(self):
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.write(self.inputs / "scan.pdf")
        self.assertEqual(self.prepare(), {"verified_slips": 1, "review_items": 1})
        src = next(p for p in read_json(self.year / "slip-proposals.json")["candidates"] if "scan" in p["path"])
        self.assertEqual(src["mode"], "visual-review")

    def test_prior_year_source_reconciles_in_its_own_namespace(self):
        folder = self.case / "years" / "2024"
        shutil.copytree(DEMO / "2024", folder, dirs_exist_ok=True)
        self.args.year = 2024
        self.prepare()
        old = read_json(folder / "slips.json")[0]
        self.assertEqual((old["year"], old["boxes"]["14"]), (2024, "20000.00"))
        self.args.year = 2025
        self.prepare()
        self.assertNotEqual(read_json(self.year / "slips.json")[0]["id"], old["id"])


if __name__ == "__main__":
    unittest.main()
