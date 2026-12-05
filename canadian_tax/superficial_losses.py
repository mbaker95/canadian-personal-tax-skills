"""61-day candidate workpaper. Affiliated accounts and successor basis require review."""
from datetime import date, timedelta
from decimal import Decimal
from .readers.generic_csv import number


def screen(legs, dispositions, controls):
    candidates, problems = [], []
    sales = [r for r in dispositions if number(r["gain_before_adjustments"]) < 0]
    for row in sales:
        day = date.fromisoformat(row["day"])
        first, last = (day - timedelta(days=30)).isoformat(), (day + timedelta(days=30)).isoformat()
        holding = Decimal(0)
        purchases = Decimal(0)
        purchase_refs = []
        issues = []
        assets = [
            r for r in legs if r["asset"] == row["asset"] or r["fee_currency"] == row["asset"]
        ]
        for r in assets:
            if r["day"] > last:
                continue
            if r["asset"] == row["asset"]:
                qty = number(r["units"] or "0")
                if r["kind"] in {"buy", "reward", "opening", "transfer-in"}:
                    holding += qty
                elif r["kind"] in {"sell", "transfer-out"}:
                    holding -= qty
                if first <= r["day"] <= last and r["kind"] in {"buy", "reward"}:
                    purchases += qty
                    purchase_refs.append(r["id"])
                    if r["account_type"] != "taxable":
                        issues.append(
                            "Replacement in registered, affiliated or unconfirmed account"
                        )
                if r["kind"] == "opening" and first <= r["day"] <= last:
                    issues.append(
                        "Opening balance falls within testing window; obtain acquisition history"
                    )
                if r["kind"] in {"collateral-in", "collateral-out", "loan", "repayment", "review"}:
                    issues.append(
                        "Check beneficial ownership of transferred, pledged or borrowed property"
                    )
            if r["fee_currency"] == row["asset"]:
                holding -= number(r["fee"])
        if not controls.get("coverage_start") or controls["coverage_start"] > first:
            issues.append("Missing evidence for start of purchase window")
        if not controls.get("coverage_end") or controls["coverage_end"] < last:
            issues.append("Missing evidence through day 30 after sale")
        if not controls.get("affiliates_and_rights_checked"):
            issues.append("Confirm affiliated holdings and rights to acquire identical property")
        if holding < 0:
            issues.append("End-of-window holdings do not reconcile")
        qty = number(row["units"])
        at_risk = min(qty, purchases, max(holding, Decimal(0)))
        potential = -number(row["gain_before_adjustments"]) * at_risk / qty
        candidates.append(
            {
                "ref": row["ref"],
                "asset": row["asset"],
                "first": first,
                "last": last,
                "end_units": str(holding),
                "window_purchases": str(purchases),
                "purchase_refs": purchase_refs,
                "candidate_units": str(at_risk),
                "candidate_amount": str(potential),
                "issues": sorted(set(issues)),
            }
        )
    for c in candidates:
        if c["purchase_refs"] and any(
            c is not other
            and c["asset"] == other["asset"]
            and set(c["purchase_refs"]) & set(other["purchase_refs"])
            for other in candidates
        ):
            c["issues"].append(
                "Shared replacement purchases; allocate only once and recalculate subsequent ACB"
            )
        if number(c["candidate_amount"]) != 0:
            c["issues"].append(
                "Review disallowance, exceptions, recipient and its impact on subsequent ACB"
            )
        for issue in c["issues"]:
            problems.append({"ref": c["ref"], "issue": issue})
    return {"candidates": candidates, "exceptions": problems}
