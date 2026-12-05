"""List gross cash components with a separate economic and tax decision trail."""
from collections import defaultdict
from decimal import Decimal
from .readers.generic_csv import number


def summarize(legs):
    totals = defaultdict(lambda: {"amount": Decimal(0), "fees": Decimal(0), "events": 0})
    derivative = defaultdict(
        lambda: {
            "reported": Decimal(0),
            "fill_fees": Decimal(0),
            "funding_after_fees": Decimal(0),
            "incomplete": False,
        }
    )
    items, issues = [], []
    for r in legs:
        key = r["kind"]
        if r["account_type"] in {"registered", "affiliated"}:
            continue
        if (
            key in {"buy", "sell", "opening", "transfer-in", "transfer-out"}
            and r["treatment"] == "capital"
        ):
            continue
        rec = {
            "ref": r["id"],
            "asset": r["asset"],
            "account": r["account"],
            "kind": key,
            "amount_cad": r["value_cad"],
            "fee_cad": r["fee_cad"],
            "treatment": r["treatment"],
        }
        if key != "unrealized":
            totals[key]["events"] += 1
            if r["value_cad"]:
                totals[key]["amount"] += number(r["value_cad"])
            if r["fee_cad"]:
                totals[key]["fees"] += number(r["fee_cad"])
        if key in {"perp-open", "perp-close", "liquidation", "funding"}:
            d = derivative[r["account"]]
            d["terms"] = r.get("derivative_terms", {})
            if not r["value_cad"] or not r["fee_cad"] or r.get("terms_issue"):
                d["incomplete"] = True
            elif key == "funding":
                d["funding_after_fees"] += number(r["value_cad"]) - number(r["fee_cad"])
            else:
                d["reported"] += number(r["value_cad"])
                d["fill_fees"] += number(r["fee_cad"])
            if r.get("terms_issue"):
                issues.append({"ref": r["id"], "issue": r["terms_issue"]})
            if not d["terms"]:
                issues.append(
                    {
                        "ref": r["id"],
                        "issue": "Reconcile gross settlement, fee convention and collateral denomination",
                    }
                )
            issues.append(
                {
                    "ref": r["id"],
                    "issue": "Map settlement to documented tax character and reconcile cash and collateral before claiming",
                }
            )
        elif r["treatment"] == "business" and key in {"buy", "sell", "opening"}:
            issues.append(
                {
                    "ref": r["id"],
                    "issue": "Prepare trading inventory, disposition and expense workpapers using business treatment",
                }
            )
        elif key not in {"unrealized", "cash"} and (
            r["treatment"] == "pending"
            or key
            in {"review", "reward", "loan", "repayment", "collateral-in", "collateral-out", "fee"}
        ):
            issues.append(
                {
                    "ref": r["id"],
                    "issue": "Record supported treatment, cash or collateral reconciliation, and source facts",
                }
            )
        items.append(rec)
    scenarios = []
    for account, d in derivative.items():
        if d["incomplete"]:
            scenarios.append(
                {"account": account, "status": "valuation or settlement terms incomplete"}
            )
            continue
        inclusive = d["reported"] + d["funding_after_fees"]
        exclusive = inclusive - d["fill_fees"]
        mode = d["terms"].get("reported_pnl")
        scenarios.append(
            {
                "account": account,
                "if_pnl_includes_fill_fees": str(inclusive),
                "if_pnl_excludes_fill_fees": str(exclusive),
                "confirmed_economic_result": str(
                    inclusive if mode == "net_after_fee" else exclusive
                )
                if mode
                else None,
                "terms_evidence": d["terms"].get("evidence"),
            }
        )
    return {
        "rows": items,
        "derivative_scenarios_cad": scenarios,
        "components": {
            k: {name: str(v) if isinstance(v, Decimal) else v for name, v in rec.items()}
            for k, rec in totals.items()
        },
        "exceptions": issues,
    }
