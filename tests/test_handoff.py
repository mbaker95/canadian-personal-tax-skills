"""Synthetic multi-year and save/reopen boundary checks."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from canadian_tax.__main__ import main
from canadian_tax.storage import read_json, write_json


class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "practice"
        self.cli("case", "init", "--years", "2022", "2023", "2024", "2025")

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = main([*args, "--case", str(self.root)])
        self.assertEqual(code, 0, args)
        return json.loads(out.getvalue())

    def test_four_year_recalculation_and_carryforward(self):
        for year in range(2022, 2026):
            item = {
                "same_inclusion_rate": True,
                "evidence_ids": ["fictional-assessment"],
                "new_loss": "80.00" if year == 2022 else "0",
                "claim": "40.00" if year == 2025 else "0",
                "taxable_gains": "50.00" if year == 2025 else "0",
                "carryback": "0",
            }
            if year == 2022:
                item["assessed_opening"] = "0"
            write_json(
                self.root / f"years/{year}/facts.json", {"net_capital_loss": item}
            )
        rows = self.cli("return", "roll-forward", "--year", "2025")
        self.assertEqual(rows[-1]["used_line_25300"], "40.00")
        path = self.root / "years/2022/facts.json"
        facts = read_json(path)
        facts["net_capital_loss"]["new_loss"] = "60.00"
        write_json(path, facts)
        updated = self.cli("return", "roll-forward", "--year", "2025")
        self.assertNotEqual(rows[-1], updated[-1])

    def test_modified_original_and_missing_observations_block_review(self):
        fixture = Path(__file__).resolve().parents[1] / "examples/first-return/2025"
        folder = self.root / "years/2025"
        shutil.copytree(fixture, folder, dirs_exist_ok=True)
        for group, action in [
            ("records", "index"),
            ("records", "extract-slips"),
            ("records", "reconcile-slips"),
            ("return", "build"),
            ("software", "prepare-entry"),
        ]:
            self.cli(group, action, "--year", "2025")
        slips = read_json(folder / "slips.json")
        self.assertEqual(len(slips), 1)
        self.assertEqual(float(slips[0]["boxes"]["14"]), 42000)
        before = self.cli("review", "run", "--year", "2025")
        self.assertTrue(any(item["kind"] == "software" for item in before["issues"]))
        (folder / "inputs/extra.txt").write_text("Fictional additional evidence.")
        result = self.cli("review", "run", "--year", "2025")
        self.assertTrue(any("changed" in str(item) for item in result["issues"]))
