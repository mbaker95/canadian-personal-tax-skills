"""Account-wide taxable identical-property pool, before loss adjustments."""
from collections import defaultdict
from decimal import Decimal
from .readers.generic_csv import number

ZERO = Decimal(0)


def calculate(legs, confirmed_transfer_ids):
    pools = defaultdict(lambda: {"units": ZERO, "cost": ZERO, "known": True})
    dispositions, issues = [], []
    matched = set(confirmed_transfer_ids)

    def flag(r, asset, message, *, taint=True):
        issues.append({"ref": r["id"], "asset": asset, "issue": message})
        if taint:
            pools[asset]["known"] = False

    def dispose(r, asset, qty, proceeds, selling_fee, kind):
        pool = pools[asset]
        if qty > pool["units"] or not pool["known"]:
            flag(r, asset, "Insufficient or unreliable opening units/cost; supply prior history")
            return
        cost = pool["cost"] if qty == pool["units"] else pool["cost"] * qty / pool["units"]
        pool["units"] -= qty
        pool["cost"] -= cost
        dispositions.append(
            {
                "ref": r["id"],
                "asset": asset,
                "day": r["day"],
                "kind": kind,
                "units": str(qty),
                "proceeds": str(proceeds),
                "cost": str(cost),
                "expenses": str(selling_fee),
                "gain_before_adjustments": str(proceeds - cost - selling_fee),
            }
        )

    for r in legs:
        asset = r["asset"]
        if r["account_type"] in {"registered", "affiliated"}:
            continue
        if r["account_type"] == "unknown":
            flag(r, asset, "Confirm account type")
            continue
        kind = r["kind"]
        if kind in {"perp-close", "perp-open", "funding", "liquidation", "unrealized"}:
            continue
        if kind in {
            "cash",
            "review",
            "loan",
            "repayment",
            "collateral-in",
            "collateral-out",
            "fee",
        }:
            if kind != "cash" or number(r["fee"]):
                flag(
                    r,
                    asset,
                    "Review movement and fee allocation before treating capital pool as final",
                    taint=kind != "cash",
                )
            continue
        if r["treatment"] == "business":
            continue
        if r["treatment"] == "pending":
            flag(r, asset, "Document capital or business treatment")
            continue
        if kind.startswith("transfer-") and r["id"] not in matched:
            flag(r, asset, "Unmatched transfer affects quantity or cost reconciliation")
            continue
        if r["valuation_issues"]:
            flag(r, asset, "; ".join(r["valuation_issues"]))
            continue
        qty = number(r["units"])
        fee = number(r["fee_cad"])
        fee_units = number(r["fee"])
        pool = pools[asset]
        if kind in {"opening", "buy", "reward"}:
            if not r["value_cad"]:
                flag(r, asset, "Supply documented opening cost or acquisition value")
                continue
            pool["units"] += qty
            pool["cost"] += number(r["value_cad"]) + fee
        elif kind == "sell":
            dispose(r, asset, qty, number(r["value_cad"]), fee, kind)
        if fee_units and r["fee_currency"] != "CAD":
            dispose(r, r["fee_currency"], fee_units, fee, ZERO, "fee asset disposition")
        if fee_units and kind.startswith("transfer-"):
            flag(
                r, asset, "Transfer fee retained; review its deductibility separately", taint=False
            )
        if kind == "reward":
            flag(
                r,
                asset,
                "Verify reward characterization, income and resulting acquisition cost",
                taint=False,
            )
    balances = {
        asset: {"units": str(p["units"]), "cost": str(p["cost"]), "known": p["known"]}
        for asset, p in pools.items()
    }
    return {"dispositions": dispositions, "balances": balances, "exceptions": issues}
