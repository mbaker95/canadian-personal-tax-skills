"""Identify transfers conservatively and preserve all fee evidence."""
from datetime import datetime
from .readers.generic_csv import number


def match(legs, owned_accounts):
    outs = [r for r in legs if r["kind"] == "transfer-out"]
    ins = [r for r in legs if r["kind"] == "transfer-in"]
    candidates = {}
    reverse = {}
    for out in outs:
        hits = []
        if out["account"] in owned_accounts:
            for inbound in ins:
                if inbound["account"] not in owned_accounts or inbound["account"] == out["account"]:
                    continue
                if inbound["asset"] != out["asset"] or number(inbound["units"]) != number(
                    out["units"]
                ):
                    continue
                delta = datetime.fromisoformat(inbound["time"]) - datetime.fromisoformat(
                    out["time"]
                )
                if not 0 <= delta.total_seconds() <= 72 * 3600:
                    continue
                if out["link"] and inbound["link"] and out["link"] != inbound["link"]:
                    continue
                hits.append(inbound)
        candidates[out["id"]] = hits
        for r in hits:
            reverse.setdefault(r["id"], []).append(out["id"])
    pairs, matched, issues = [], set(), []
    for out in outs:
        hits = candidates[out["id"]]
        if len(hits) != 1 or len(reverse[hits[0]["id"]]) != 1:
            continue
        inbound = hits[0]
        if {out["account_type"], inbound["account_type"]} != {"taxable"}:
            issues.append(
                {
                    "ref": out["id"],
                    "issue": "Review registered, affiliated or unknown-account transfer and any deemed disposition",
                }
            )
            continue
        if out["treatment"] != inbound["treatment"] or out["treatment"] == "pending":
            issues.append({"ref": out["id"], "issue": "Review transfer between tax treatments"})
            continue
        matched.update([out["id"], inbound["id"]])
        pairs.append(
            {
                "out": out["id"],
                "in": inbound["id"],
                "asset": out["asset"],
                "units": out["units"],
                "out_fee": out["fee"],
                "out_fee_asset": out["fee_currency"],
                "basis": "same transfer reference"
                if out["link"] and out["link"] == inbound["link"]
                else "unique amount, accounts and time candidate",
            }
        )
        if not out["link"] or out["link"] != inbound["link"]:
            issues.append(
                {
                    "ref": out["id"],
                    "issue": "Confirm candidate transfer by assigning the same verified transfer reference to both legs",
                }
            )
            matched.difference_update([out["id"], inbound["id"]])
    for r in outs + ins:
        if r["id"] not in matched:
            issues.append(
                {"ref": r["id"], "issue": f"Unconfirmed {r['kind']} of {r['units']} {r['asset']}"}
            )
    return {"pairs": pairs, "confirmed_ids": sorted(matched), "exceptions": issues}
