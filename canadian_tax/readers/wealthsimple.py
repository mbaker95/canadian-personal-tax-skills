"""Wealthsimple activity CSV, using documented columns of supported export profiles."""
from .generic_csv import leg, rows, number, stable_id


def read(path, opts):
    required = {
        "transaction_date",
        "transaction_type",
        "symbol",
        "quantity",
        "net_cash_amount",
        "currency",
    }
    seen = set()
    for line, r in rows(path, required):
        raw_kind = r["transaction_type"].upper()
        asset = r["symbol"] or r["currency"]
        kind = {"BUY": "buy", "SELL": "sell"}.get(raw_kind, "review")
        signature = stable_id(r)
        ref = r.get("transaction_id") or signature
        if ref in seen:
            raise ValueError(
                f"Indistinguishable Wealthsimple rows at row {line}; supply verified transaction IDs"
            )
        seen.add(ref)
        currency = r["currency"].upper()
        net = abs(number(r["net_cash_amount"]))
        commission = abs(number(r.get("commission") or "0"))
        # Net cash already includes commissions. Reconstruct gross exactly once.
        gross = net - commission if kind == "buy" else net + commission
        yield line, leg(
            ref=ref,
            time=r["transaction_date"],
            account=opts.account,
            account_type=opts.account_type,
            asset=asset,
            kind=kind,
            units=str(abs(number(r["quantity"] or 0))),
            amount=str(gross),
            currency=currency,
            fee=str(commission),
            fee_currency=currency,
            treatment=opts.treatment,
            source_zone=opts.source_zone,
            note=f"Wealthsimple {raw_kind}; reconstructed from net cash",
        )
