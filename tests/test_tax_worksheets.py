import csv
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from io import BytesIO

from canadian_tax import benefits, carryforwards, resources, worksheets
from canadian_tax.storage import read_json, write_json

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class WorksheetTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        write_json(
            self.root / "case.json",
            {"schema_version": 1, "years": list(resources.YEARS)},
        )

    def folder(self, year):
        return self.root / "years" / str(year)

    def simulate(self, year, facts, slips):
        folder = self.folder(year)
        write_json(folder / "facts.json", facts)
        write_json(folder / "slips.json", slips)
        args = SimpleNamespace(case=str(self.root), year=year)
        worksheets.run(args)
        return {
            (r["form"], r["line"]): r["amount"]
            for r in read_json(folder / "lines.json")
        }, read_json(folder / "return-issues.json")

    def test_all_jurisdictions_both_languages_and_publication(self):
        for year in resources.YEARS:
            for code in resources.JURISDICTIONS:
                rows_by_language = [
                    resources.select(year, code, language) for language in ("en", "fr")
                ]
                for en, fr in zip(*rows_by_language, strict=True):
                    self.assertEqual(en["id"], fr["id"])
                    self.assertNotEqual(en["url"], fr["url"])
                    self.assertEqual(en["year"], year)
                rows = rows_by_language[0]
                self.assertEqual(
                    any(
                        r["form"] == "T1" and r["status"] == "awaiting-final-package"
                        for r in rows
                    ),
                    year == 2026,
                )
                self.assertEqual(
                    any(r["id"] == "TP1-package" for r in rows), code == "QC"
                )
        rates = resources.data("brackets.json")
        for year, regions in rates.items():
            self.assertEqual(set(regions), {"CA", *resources.JURISDICTIONS})
            for bands in regions.values():
                tops = [int(b[0]) for b in bands if b[0] is not None]
                self.assertEqual(tops, sorted(set(tops)))
                percentages = [Decimal(b[1]) for b in bands]
                self.assertEqual(percentages, sorted(percentages))
                self.assertTrue(all(0 < p < 35 for p in percentages))
        self.assertEqual(
            worksheets.progressive_tax(Decimal(60000), rates["2025"]["CA"]),
            Decimal("8857.51"),
        )
        self.assertEqual(
            worksheets.progressive_tax(Decimal(70000), rates["2025"]["AB"]),
            Decimal("5800.00"),
        )

    def test_nationwide_tax_and_refund_for_youth_savings(self):
        path = EXAMPLES / "nationwide"
        facts = read_json(path / "facts.json")
        slips = read_json(path / "slips.json")
        with (path / "youth-2025.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            {row["jurisdiction"] for row in rows}, set(resources.JURISDICTIONS)
        )
        for expected in rows:
            j = expected["jurisdiction"]
            with self.subTest(jurisdiction=j):
                result, issues = self.simulate(2025, dict(facts, jurisdiction=j), slips)
                self.assertEqual(issues, [])
                self.assertEqual(result["T1", "40400"], expected["federal_gross"])
                self.assertEqual(result["T1", "48400"], expected["federal_refund"])
                self.assertEqual(
                    result.get(("T1", "47900"), "0.00"), expected["territorial_credit"]
                )
                self.assertEqual(
                    result[("TP-1", "401") if j == "QC" else (j + "428", "gross-tax")],
                    expected["provincial_gross"],
                )
                if j == "QC":
                    self.assertEqual(result["TP-1", "478"], expected["tp1_refund"])
                    self.assertEqual(result["TP-1", "299"], "500.00")

    def test_youth_exclusions_and_unpublished_rules(self):
        path = EXAMPLES / "nationwide"
        facts = read_json(path / "facts.json")
        slips = read_json(path / "slips.json")
        for key, value in (
            ("age_at_year_end", 18),
            ("own_earned_savings", False),
            ("northern_deduction_checked", False),
            ("lives_with_parent_without_rent", False),
            ("income_complete", False),
        ):
            result, issues = self.simulate(2025, dict(facts, **{key: value}), slips)
            self.assertTrue(issues)
            self.assertNotIn(("T1", "48400"), result)
        result, issues = self.simulate(
            2026, dict(facts, year=2026), [dict(slips[0], year=2026)]
        )
        self.assertTrue(issues)
        self.assertNotIn(("T1", "48400"), result)

    def test_bc_single_sales_tax_credit(self):
        for year in (2024, 2025):
            facts = read_json(EXAMPLES / "first-return" / str(year) / "facts.json")
            for income, eligible, expected in (
                (1000, True, "75.00"), (15000, True, "75.00"),
                (16000, True, "55.00"), (18750, True, "0.00"),
                (1000, False, "0.00"), (1000, None, None),
            ):
                with self.subTest(year=year, income=income, eligible=eligible):
                    slip = dict(id="example", type="T5", year=year, currency="CAD",
                                status="verified", evidence_ids=["bank"], boxes={"13": str(income)})
                    inputs = dict(facts, bc_sales_tax_credit_eligible=eligible)
                    lines, issues = self.simulate(year, inputs, [slip])
                    if expected is None:
                        self.assertTrue(issues)
                        self.assertNotIn(("T1", "48400"), lines)
                        self.assertNotIn(("T1", "48500"), lines)
                    else:
                        self.assertFalse(issues)
                        self.assertEqual(lines["T1", "48200"], expected)
                        self.assertEqual(lines.get(("T1", "47900"), "0.00"), expected)
                        if income == 1000:
                            self.assertEqual(lines["T1", "48400"], expected)

    def test_both_amended_payroll_example_totals(self):
        # Fixed cent results from the 5010-R, BC428, Schedule 8 and Schedule 6 lines.
        for year, expected in (
            (2024, ("19835.00", "232.24", "0.00", "1590.00", "2857.76")),
            (2025, ("41615.00", "3105.97", "1320.08", "0.00", "573.95")),
        ):
            folder = EXAMPLES / "first-return" / str(year)
            doc = max(
                read_json(folder / "slip-confirmations.json")["documents"],
                key=lambda d: d["slips"][0]["revision"],
            )
            slip = dict(
                doc["slips"][0],
                id="fixture",
                status="verified",
                evidence_ids=[doc["evidence_id"]],
            )
            facts = read_json(folder / "facts.json")
            result, issues = self.simulate(year, facts, [slip])
            self.assertEqual(issues, [])
            self.assertEqual(
                tuple(
                    result["T1", line]
                    for line in ("26000", "42000", "42800", "45300", "48400")
                ),
                expected,
            )
            self.assertEqual(
                worksheets.current_inputs(self.folder(year)),
                read_json(self.folder(year) / "worksheet-inputs.json"),
            )
            write_json(
                self.folder(year) / "facts.json", dict(facts, income_complete=False)
            )
            self.assertNotEqual(
                worksheets.current_inputs(self.folder(year)),
                read_json(self.folder(year) / "worksheet-inputs.json"),
            )

    def test_loss_continuity_claims_and_unknown_gaps(self):
        base = {
            "same_inclusion_rate": True,
            "evidence_ids": ["statement"],
            "taxable_gains": "0",
            "new_loss": "100",
            "claim": "0",
            "carryback": "0",
        }
        write_json(
            self.folder(2022) / "facts.json",
            {"net_capital_loss": dict(base, assessed_opening="0")},
        )
        write_json(
            self.folder(2023) / "facts.json",
            {
                "net_capital_loss": dict(
                    base, new_loss="0", claim="40", taxable_gains="40"
                )
            },
        )
        rows = carryforwards.calculate(self.root, 2023)
        self.assertEqual(rows[-1]["closing"], "60.00")
        self.assertEqual(rows[-1]["basis"], "unassessed-prior-draft")
        write_json(self.folder(2025) / "facts.json", {"net_capital_loss": base})
        with self.assertRaisesRegex(ValueError, "opening balance unknown"):
            carryforwards.calculate(self.root, 2025)
        write_json(
            self.folder(2025) / "facts.json",
            {
                "net_capital_loss": dict(
                    base,
                    assessed_opening="70",
                    new_loss="0",
                    claim="71",
                    taxable_gains="100",
                )
            },
        )
        with self.assertRaisesRegex(ValueError, "exceeds"):
            carryforwards.calculate(self.root, 2025)

    def test_carryback_destination_matches_election_and_has_capacity(self):
        target = {
            "year": 2022,
            "amount": "25",
            "remaining_taxable_gains": "25",
            "evidence_ids": ["fictional-assessment"],
        }
        loss = {
            "same_inclusion_rate": True,
            "assessed_opening": "0",
            "evidence_ids": ["fictional-election"],
            "taxable_gains": "0",
            "new_loss": "100",
            "claim": "0",
            "carryback": "25",
            "carryback_targets": [target],
        }
        path = self.folder(2025) / "facts.json"
        write_json(path, {"net_capital_loss": loss})
        self.assertEqual(
            carryforwards.calculate(self.root, 2025)[0]["closing"], "75.00"
        )
        for change in (
            {"year": 2021},
            {"remaining_taxable_gains": "24"},
            {"amount": "24"},
            {"evidence_ids": []},
        ):
            write_json(
                path,
                {
                    "net_capital_loss": dict(
                        loss, carryback_targets=[dict(target, **change)]
                    )
                },
            )
            with self.assertRaisesRegex(ValueError, "carryback"):
                carryforwards.calculate(self.root, 2025)

    def test_benefit_parameters_and_unknown_paid(self):
        base = {
            "stable_eligible_household": True,
            "partner": False,
            "eligible_children": 0,
            "adjusted_family_net_income": "0",
            "family_net_income": "0",
        }
        for year, amount in (
            (2022, "325.00"),
            (2023, "340.00"),
            (2024, "349.00"),
            (2025, "445.00"),
        ):
            result = benefits.estimate(year, base)
            self.assertEqual(result["annual_entitlement"], amount)
            self.assertIsNone(result["estimated_remaining"])
        self.assertEqual(
            benefits.estimate(
                2025, dict(base, eligible_children=1, verified_paid="100")
            )["estimated_remaining"],
            "1024.00",
        )
        self.assertEqual(
            benefits.estimate(2025, dict(base, adjusted_family_net_income="100000"))[
                "annual_entitlement"
            ],
            "0.00",
        )
        self.assertEqual(benefits.estimate(2026, base)["status"], "pending-rules")
        self.assertEqual(benefits.estimate(2025, {})["status"], "facts-required")

    def test_source_snapshot_recovers_but_preserves_drift_receipt(self):
        row = resources.select(2025, "BC", topic="package")[0]
        with patch("canadian_tax.resources.build_opener") as opener:
            opener.return_value.open.side_effect = [
                BytesIO(b"<h1>2025 BC package</h1>"),
                BytesIO(b"<h1>2025 BC updated package</h1>"),
                OSError("offline"),
            ]
            a, b, c = [resources.check(self.folder(2025), [row])[0] for _ in range(3)]
        self.assertEqual(b["check_status"], "content-changed-review")
        self.assertNotEqual(a["sha256"], b["sha256"])
        self.assertEqual(c["previous_sha256"], b["sha256"])
        self.assertEqual(c["check_status"], "unavailable")
        self.assertEqual(
            len(list((self.folder(2025) / "source-cache").glob("*.html"))), 2
        )
