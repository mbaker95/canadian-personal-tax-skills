import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Args

from canadian_tax import case, entry_sheet, software_state, review, report
from canadian_tax.storage import write_json, read_json, case_lock


class CaseTests(unittest.TestCase):
    def test_busy_case_recovers_after_release(self):
        with case_lock(self.root):
            with self.assertRaisesRegex(ValueError, "Another command"):
                with case_lock(self.root):
                    self.fail("Concurrent write lock acquired")
        with case_lock(self.root):
            self.assertTrue(self.root.exists())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "case"
        self.args = Args(
            case=self.root, years=[2025], year=2025, profile="generic", pdf=False
        )
        case.init(self.args)
        self.folder = self.root / "years/2025"

    def setup_lines(self):
        write_json(self.folder / "facts.json", {"jurisdiction": "BC"})
        write_json(
            self.folder / "lines.json",
            [
                {
                    "form": "T1",
                    "line": "15000",
                    "label": "Total income",
                    "amount": "100.00",
                    "source": "synthetic benchmark",
                    "status": "verified",
                    "evidence_ids": [],
                }
            ],
        )
        (self.folder / "evidence.csv").write_text("id\n")
        entry_sheet.prepare(self.args)

    def checkpoint(self, rows):
        path = self.root / "observations.json"
        write_json(path, rows)
        software_state.checkpoint(
            Args(
                case=self.root,
                year=2025,
                observed_year=2025,
                observations=path,
                product="Synthetic test harness",
                version="1",
                section="Summary",
                after_reopen=True,
            )
        )

    def test_resume_preserves_facts(self):
        facts = {"jurisdiction": "NU", "resident": True}
        write_json(self.folder / "facts.json", facts)
        case.init(Args(case=self.root, years=[2024]))
        self.assertEqual(read_json(self.folder / "facts.json"), facts)
        self.assertEqual(
            [r["year"] for r in case.status(self.args)["years"]], [2024, 2025]
        )

    def test_unsafe_destinations(self):
        path = Path(self.tmp.name) / "repo"
        (path / ".git").mkdir(parents=True)
        with self.assertRaises(ValueError):
            case.init(Args(case=path / "private", years=[2025]))

    def test_checkpoint_reopen_and_mismatch(self):
        self.setup_lines()
        self.assertTrue(software_state.discrepancies(self.folder))
        self.checkpoint([{"id": "T1/15000", "value": "100"}])
        self.assertEqual(software_state.discrepancies(self.folder), [])
        self.checkpoint(
            [{"id": "T1/15000", "value": "100"}, {"id": "T1/15000", "value": "99.99"}]
        )
        diff = software_state.discrepancies(self.folder)
        self.assertTrue(any("Duplicate" in issue for issue in diff))
        self.assertTrue(any("99.99" in issue for issue in diff))

    def test_changed_lines_require_new_observations(self):
        self.setup_lines()
        self.checkpoint([{"id": "T1/15000", "value": "100.00"}])
        lines = read_json(self.folder / "lines.json")
        lines[0]["amount"] = "120.00"
        write_json(self.folder / "lines.json", lines)
        self.assertGreaterEqual(len(software_state.discrepancies(self.folder)), 2)

    def test_incomplete_year_handoff(self):
        result = review.evaluate(self.root, 2025)
        self.assertEqual(result["status"], "review_items")
        report.export(self.args)
        self.assertIn("pending", (self.root / "review.md").read_text())
