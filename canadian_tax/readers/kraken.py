"""Kraken spot ledger. Pair trade legs by provider reference within one export."""
from collections import defaultdict
from .generic_csv import leg, rows, number

FIAT = {"CAD", "USD", "GBP", "EUR", "JPY", "CHF", "AUD"}
ALIASES = {
    "XXBT": "BTC",
    "XBT": "BTC",
    "XETH": "ETH",
    "XXDG": "DOGE",
    **{"Z" + asset: asset for asset in FIAT},
}


def read(path, opts):
    groups = defaultdict(list)
    for line, r in rows(path, {"txid", "refid", "time", "type", "asset", "amount", "fee"}):
        if not r["txid"]:
            raise ValueError(f"Missing Kraken ledger ID at row {line}")
        groups[r["refid"] or r["txid"]].append((line, r))
    for ref, group in groups.items():
        for line, r in group:
            asset = ALIASES.get(r["asset"], r["asset"])
            qty = number(r["amount"])
            fee = r["fee"]
            fee_asset = r.get("feecurrency") or asset
            other = [
                b
                for _, b in group
                if b["txid"] != r["txid"]
                and b["type"] in {"trade", "spend", "receive"}
                and number(b["amount"]) * qty < 0
            ]
            kind, amount, currency = "review", "", asset
            if r["type"] in {"trade", "spend", "receive"} and len(other) == 1 and len(group) == 2:
                counter = other[0]
                currency = ALIASES.get(counter["asset"], counter["asset"])
                counter_fee_asset = counter.get("feecurrency") or currency
                if asset == "CAD":
                    kind = "cash"
                    currency = "CAD"
                    amount = str(qty)
                    if not number(counter["fee"]) and ALIASES.get(fee_asset, fee_asset) == "CAD":
                        fee = "0"
                else:
                    kind = "buy" if qty > 0 else "sell"
                    amount = str(abs(number(counter["amount"])))
                    if (
                        currency == "CAD"
                        and not number(fee)
                        and ALIASES.get(counter_fee_asset, counter_fee_asset) == "CAD"
                    ):
                        fee, fee_asset = counter["fee"], "CAD"
            elif r["type"] in {"deposit", "withdrawal"} and qty:
                kind = "transfer-in" if qty > 0 else "transfer-out"
            elif (
                r["type"] in {"staking", "earn"}
                and r.get("subtype", "").lower() in {"reward", "rewards"}
                and qty > 0
            ):
                kind = "reward"
            yield line, leg(
                ref=r["txid"],
                time=r["time"],
                account=opts.account,
                account_type=opts.account_type,
                asset=asset,
                kind=kind,
                units=str(abs(qty)),
                amount=amount,
                currency=currency,
                fee=fee,
                fee_currency=ALIASES.get(fee_asset, fee_asset),
                treatment=opts.treatment,
                note=f"Kraken {r['type']} {r.get('subtype','')}; group {ref}",
                source_zone=opts.source_zone or "UTC",
            )
