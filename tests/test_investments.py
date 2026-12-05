import argparse
import json
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from canadian_tax import case, import_transactions as invest
from canadian_tax import capital, fx, superficial_losses, trading_activity, transfers
from canadian_tax.readers import generic_csv
from canadian_tax.storage import read_json

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "investor"


def record(
    ref,
    kind,
    day,
    units="",
    amount="",
    asset="TEST",
    *,
    account="A",
    account_type="taxable",
    treatment="capital",
    fee="0",
    fee_currency="CAD",
    link=""
):
    row = generic_csv.leg(
        ref=ref,
        time=day + "T12:00:00Z",
        account=account,
        account_type=account_type,
        asset=asset,
        kind=kind,
        units=units,
        amount=amount,
        currency="CAD",
        fee=fee,
        fee_currency=fee_currency,
        treatment=treatment,
        link=link,
    )
    row.update(id=ref, day=day)
    return row


def legs(*rows):
    return fx.convert(list(rows), {})


class InvestorCaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "case"
        case.init(argparse.Namespace(case=self.root, years=[2025]))
        self.p = argparse.ArgumentParser()
        invest.register(self.p.add_subparsers(required=True))

    def cli(self, *args):
        a = self.p.parse_args(["invest", *map(str, args), "--case", str(self.root)])
        return a.run(a)

    def ingest(
        self,
        filename,
        reader="generic",
        account="taxable-demo",
        account_type="taxable",
        treatment="capital",
        zone="America/Edmonton",
    ):
        return self.cli(
            "import",
            "--file",
            filename,
            "--reader",
            reader,
            "--account",
            account,
            "--account-type",
            account_type,
            "--tax-zone",
            zone,
            "--source-zone",
            zone,
            "--treatment",
            treatment,
        )

    def test_crossyear_partial_losses_registered_repurchase(self):
        self.ingest(EXAMPLES / "taxable.csv")
        self.ingest(
            EXAMPLES / "registered.csv", account="registered-demo", account_type="registered"
        )
        self.cli("summarize", "--year", 2025, "--controls", EXAMPLES / "controls.json")
        work = read_json(self.root / "investments" / "summary-2025.json")
        # 15 units cost 183. Six sold for 96 less 2 fee -> 20.80 gain.
        # Five later sold for 35 less 1 fee -> 27.00 loss. Three repurchased in registered account.
        self.assertEqual(
            [D(r["gain_before_adjustments"]) for r in work["dispositions"]], [D("20.8"), D("-27")]
        )
        self.assertEqual(work["return_inputs"], [])
        self.assertEqual(work["status"], "needs-review")
        c = read_json(self.root / "investments" / "superficial-2025.json")["candidates"][0]
        self.assertEqual(D(c["candidate_amount"]), D("16.20"))
        self.assertTrue(any("registered" in i for i in c["issues"]))
        self.assertEqual(
            work["exceptions"], read_json(self.root / "years" / "2025" / "investment-issues.json")
        )
        self.assertEqual(D(work["pool_balances"]["EXAMPLE-A"]["cost"]), D("48.8"))

    def test_actual_dates_dedup_and_conflict_rollback(self):
        src = EXAMPLES / "taxable.csv"
        result = self.ingest(src)
        self.assertEqual(result["actual_first"], "2025-02-03")
        self.assertEqual(self.ingest(src)["status"], "already imported")
        state = self.root / "investments" / "imports.json"
        snapshot = state.read_text()
        change = Path(self.tmp.name) / "revised.csv"
        change.write_text(src.read_text().replace("10,100,CAD", "10,99,CAD"))
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            self.ingest(change)
        self.assertEqual(state.read_text(), snapshot)
        replacement = self.cli(
            "import",
            "--file",
            change,
            "--reader",
            "generic",
            "--account",
            "taxable-demo",
            "--account-type",
            "taxable",
            "--tax-zone",
            "America/Edmonton",
            "--source-zone",
            "America/Edmonton",
            "--treatment",
            "capital",
            "--supersedes",
            result["source_sha256"],
        )
        self.assertEqual(replacement["rows"], 4)
        db = read_json(state)
        self.assertEqual(len(db["legs"]), 4)
        self.assertIn(result["source_sha256"], db["superseded"])
        with self.assertRaisesRegex(ValueError, "superseded"):
            self.ingest(src)

    def test_confirmed_absence_vs_no_records(self):
        self.assertEqual(self.cli("summarize", "--year", 2025)["status"], "needs-review")
        note = Path(self.tmp.name) / "controls.json"
        note.write_text(
            json.dumps(
                {"confirmed_no_activity_years": ["2025"], "evidence": ["Fictional taxpayer intake"]}
            )
        )
        self.assertEqual(
            self.cli("summarize", "--year", 2025, "--controls", note)["status"], "reconciled"
        )

    def test_kraken_pair_and_statement_reader(self):
        self.ingest(EXAMPLES / "kraken.csv", reader="kraken", zone="UTC")
        self.ingest(EXAMPLES / "wealthsimple.csv", reader="wealthsimple", account="B")
        self.cli("summarize", "--year", 2025, "--controls", EXAMPLES / "controls.json")
        out = read_json(self.root / "investments" / "summary-2025.json")
        self.assertEqual(D(out["dispositions"][0]["gain_before_adjustments"]), D("6.6"))
        self.assertEqual(D(out["pool_balances"]["DEMO"]["cost"]), D(200))

    def test_perpetuals_and_funding(self):
        self.ingest(
            EXAMPLES / "hyperliquid.json", reader="hyperliquid", treatment="pending", zone="UTC"
        )
        self.cli("summarize-trading", "--rates", EXAMPLES / "quotes.csv")
        out = read_json(self.root / "investments" / "trading.json")
        self.assertEqual(D(out["components"]["perp-close"]["amount"]), D("5.4"))
        self.assertEqual(D(out["components"]["funding"]["amount"]), D("-0.2025"))
        self.assertEqual(D(out["components"]["perp-open"]["fees"]), D(".135"))
        self.assertTrue(out["exceptions"])
        self.assertIsNone(out["derivative_scenarios_cad"][0]["confirmed_economic_result"])
        controls = Path(self.tmp.name) / "terms.json"
        controls.write_text(
            json.dumps(
                {
                    "evidence": ["Fictional settlement statement"],
                    "derivative_terms": {
                        "taxable-demo": {
                            "reported_pnl": "gross_before_fee",
                            "settlement_currency": "USDC",
                            "evidence": "matched balances",
                        }
                    },
                }
            )
        )
        self.cli("summarize-trading", "--controls", controls)
        verified = read_json(self.root / "investments" / "trading.json")[
            "derivative_scenarios_cad"
        ][0]
        self.assertEqual(D(verified["confirmed_economic_result"]), D("4.9275"))

    def test_evidenced_classification_preserves_raw(self):
        self.ingest(EXAMPLES / "wealthsimple.csv", reader="wealthsimple", treatment="pending")
        cfg = json.loads((EXAMPLES / "controls.json").read_text())
        cfg["treatments"] = [
            {
                "account": "taxable-demo",
                "ref": ref,
                "evidence": "Fictional purchase-intent memo",
                "treatment": "capital",
            }
            for ref in ["example-1", "example-2"]
        ]
        path = Path(self.tmp.name) / "decisions.json"
        path.write_text(json.dumps(cfg))
        result = self.cli("summarize", "--controls", path, "--year", 2025)
        self.assertEqual(result["status"], "reconciled")
        self.assertEqual(D(result["gross_gain_before_review"]), D("6.60"))
        raw = read_json(self.root / "investments" / "imports.json")
        self.assertTrue(all(r["treatment"] == "pending" for r in raw["legs"].values()))
        self.ingest(EXAMPLES / "kraken.csv", reader="kraken", account="K", zone="UTC")
        self.assertIn(
            "changed",
            read_json(self.root / "years" / "2025" / "investment-issues.json")[0]["issue"],
        )

    def test_one_cash_leg_fee_allocated_once(self):
        src = Path(self.tmp.name) / "ledger.csv"
        src.write_text((EXAMPLES / "kraken.csv").read_text().replace("-200.00,0", "-200.00,3"))
        self.ingest(src, reader="kraken", zone="UTC")
        self.cli("calculate-capital")
        cap = read_json(self.root / "investments" / "capital.json")
        self.assertEqual(D(cap["balances"]["DEMO"]["cost"]), D(203))
        self.assertFalse(cap["exceptions"])

    def test_missing_then_inverse_fx(self):
        r = record("a", "buy", "2025-02-03", "3", "8")
        r["currency"] = "TESTFX"
        self.assertTrue(fx.convert([r], {})[0]["valuation_issues"])
        q = {
            ("TESTFX", "2025-02-03"): {
                "rate": "0.5",
                "date": "2025-02-03",
                "direction": "units_per_CAD",
                "source": "fixture",
            }
        }
        self.assertEqual(D(fx.convert([r], q)[0]["value_cad"]), D("16"))

    def test_fee_transfer_preserves_pool_and_unknown_cost_blocks(self):
        a = record("in", "opening", "2025-01-01", "4", "12")
        out = record(
            "away",
            "transfer-out",
            "2025-03-01",
            "2",
            link="verified-move",
            fee=".2",
            fee_currency="TEST",
        )
        arrive = record(
            "there", "transfer-in", "2025-03-01", "2", account="B", link="verified-move"
        )
        rows = legs(a, out, arrive)
        rows[1].update(fee_cad="1", valuation_issues=[])
        m = transfers.match(rows, {"A", "B"})
        self.assertEqual(len(m["confirmed_ids"]), 2)
        summary = capital.calculate(rows, m["confirmed_ids"])
        self.assertEqual(D(summary["balances"]["TEST"]["units"]), D("3.8"))
        self.assertEqual([d["kind"] for d in summary["dispositions"]], ["fee asset disposition"])
        bad = capital.calculate(legs(record("short", "sell", "2025-01-01", "2", "20")), [])
        self.assertFalse(bad["dispositions"])
        self.assertTrue(bad["exceptions"])

    def test_ambiguous_matches_and_unrealized(self):
        out = record("out", "transfer-out", "2025-09-01", "1")
        ins = [record(str(i), "transfer-in", "2025-09-01", "1", account=str(i)) for i in (1, 2)]
        m = transfers.match(legs(out, *ins), {"A", "1", "2"})
        self.assertEqual(m["confirmed_ids"], [])
        self.assertEqual(len(m["exceptions"]), 3)
        unreal = record("p", "unrealized", "2025-09-01", amount="-1000", treatment="pending")
        self.assertEqual(trading_activity.summarize(legs(unreal))["components"], {})

    def test_overlapping_replacements_and_missing_window(self):
        rows = legs(
            record("a", "opening", "2025-01-01", "10", "100"),
            record("x", "sell", "2025-12-20", "2", "12"),
            record("y", "sell", "2025-12-21", "3", "18"),
            record("b", "buy", "2026-01-01", "4", "24"),
        )
        c = capital.calculate(rows[:3], [])
        out = superficial_losses.screen(rows, c["dispositions"], {"coverage_end": "2025-12-31"})
        self.assertEqual(len(out["candidates"]), 2)
        self.assertTrue(all(any("Shared" in m for m in r["issues"]) for r in out["candidates"]))
        self.assertTrue(all(any("day 30" in m for m in r["issues"]) for r in out["candidates"]))

    def test_explicit_zero_basis_vs_unknown(self):
        r = record("o", "opening", "2025-01-01", "1", "")
        self.assertTrue(capital.calculate(legs(r), [])["exceptions"])
        r["amount"] = "0"
        self.assertFalse(capital.calculate(legs(r), [])["exceptions"])


if __name__ == "__main__":
    unittest.main()
