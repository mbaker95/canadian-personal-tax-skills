import importlib.util
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from canadian_tax import inventory, resources, worksheets
from canadian_tax.storage import read_json, write_json


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "adult_reference", ROOT / "examples" / "national-baseline" / "run.py"
)
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


class AdultReferenceTests(unittest.TestCase):
    def test_complete_adult_reference_in_each_jurisdiction(self):
        references = example.references()
        self.assertEqual(set(references), set(resources.JURISDICTIONS))
        with TemporaryDirectory() as temp:
            for region, expected in references.items():
                with self.subTest(region=region):
                    target = Path(temp).resolve() / region
                    result = example.build_case(target, region)
                    self.assertEqual(result["issues"], [])
                    folder = target / "years" / "2025"
                    lines = {
                        (r["form"], r["line"]): r
                        for r in read_json(folder / "lines.json")
                    }
                    inventory_ids = {r["id"] for r in inventory.indexed_rows(folder)}
                    for row in lines.values():
                        self.assertTrue(row["evidence_ids"])
                        self.assertTrue(set(row["evidence_ids"]) <= inventory_ids)
                    for line in ("12100", "15000", "23600", "26000"):
                        self.assertEqual(lines["T1", line]["amount"], "1000.00")
                    self.assertEqual(lines["T1", "40400"]["amount"], "145.00")
                    gross = (
                        ("TP-1", "401")
                        if region == "QC"
                        else (region + "428", "gross-tax")
                    )
                    self.assertEqual(
                        Decimal(lines[gross]["amount"]),
                        10 * Decimal(expected["first_rate"]),
                    )
                    for code, field in [
                        ("48200", "credit_47900"),
                        ("48400", "expected_t1_refund"),
                    ]:
                        self.assertEqual(
                            Decimal(lines["T1", code]["amount"]),
                            Decimal(expected[field]),
                        )
                    self.assertEqual(lines["T1", "43500"]["amount"], "0.00")
                    self.assertEqual(lines["T1", "48200"]["status"], "verified")
                    self.assertEqual(lines["T1", "48400"]["status"], "calculated")
                    self.assertNotIn(("T1", "48500"), lines)
                    if region == "QC":
                        self.assertEqual(lines["TP-1", "299"]["amount"], "1000.00")
                        self.assertEqual(lines["TP-1", "350"]["amount"], "18571.00")
                        self.assertEqual(lines["TP-1", "450"]["amount"], "0.00")
                        self.assertEqual(
                            Decimal(lines["TP-1", "478"]["amount"]),
                            Decimal(expected["expected_tp1_refund"]),
                        )
                    else:
                        self.assertFalse(any(form == "TP-1" for form, _ in lines))

    def test_evidence_required_for_adult_refund(self):
        with TemporaryDirectory() as temp:
            target = Path(temp)
            example.build_case(target, "MB")
            folder = target / "years" / "2025"
            manual = read_json(folder / "verified-lines.json")
            for row in manual:
                if row["line"] == "48200":
                    row["evidence_ids"] = []
            write_json(folder / "verified-lines.json", manual)
            lines, issues, _ = worksheets.build(folder)
            self.assertTrue(issues)
            self.assertFalse(any(r["line"] == "48400" for r in lines))
