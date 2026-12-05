"""Hyperliquid userFills and userFunding JSON arrays, with fee convention left visible."""
import json
from datetime import datetime, timezone
from .generic_csv import leg, number


def read(path, opts):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("Expected a userFills or userFunding JSON array")
    for line, f in enumerate(data, 1):
        if not isinstance(f, dict) or "time" not in f:
            raise ValueError(f"Unsupported Hyperliquid record {line}")
        stamp = (
            datetime.fromtimestamp(int(f["time"]) // 1000, tz=timezone.utc)
            .replace(microsecond=int(f["time"]) % 1000 * 1000)
            .isoformat()
        )
        if isinstance(f.get("delta"), dict) and f["delta"].get("type") == "funding":
            d = f["delta"]
            if not {"coin", "usdc"} <= set(d):
                raise ValueError(f"Missing funding coin or settlement at record {line}")
            yield line, leg(
                ref=f"funding:{f['time']}:{d['coin']}:{f.get('hash','')}",
                time=stamp,
                account=opts.account,
                account_type=opts.account_type,
                asset=d["coin"],
                kind="funding",
                amount=d["usdc"],
                currency="USDC",
                treatment=opts.treatment,
                note="Signed funding settlement",
            )
            continue
        required = {"tid", "coin", "dir", "sz", "fee", "feeToken", "closedPnl"}
        if not required <= set(f):
            raise ValueError(
                f"Missing Hyperliquid fields at record {line}: {sorted(required - set(f))}"
            )
        direction = f["dir"].lower()
        if f.get("liquidation"):
            kind = "liquidation"
        elif "close" in direction or " > " in direction:
            kind = "perp-close"
        elif "open" in direction:
            kind = "perp-open"
        else:
            kind = "review"
        fee = number(f["fee"])
        # Rebate sign is preserved as a separate signed cash leg for review.
        yield line, leg(
            ref=str(f["tid"]),
            time=stamp,
            account=opts.account,
            account_type=opts.account_type,
            asset=f["coin"],
            kind=kind,
            units=f["sz"],
            amount=f["closedPnl"],
            currency="USDC",
            fee=str(max(0, fee)),
            fee_currency=f["feeToken"],
            treatment=opts.treatment,
            note=f"Hyperliquid {f['dir']}; verify closedPnl fee inclusion and collateral currency",
        )
        if fee < 0:
            yield line, leg(
                ref=f"{f['tid']}:rebate",
                time=stamp,
                account=opts.account,
                account_type=opts.account_type,
                asset=f["feeToken"],
                kind="review",
                amount=str(-fee),
                currency=f["feeToken"],
                treatment=opts.treatment,
                note="Fee rebate; reconcile with settled balance",
            )
