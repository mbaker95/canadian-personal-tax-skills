"""Auditable CAD conversions with explicit quote dates and directions."""
from datetime import date
from pathlib import Path

from .readers.generic_csv import number, rows


def load_quotes(path):
    quotes = {}
    if not path:
        return quotes
    for line, r in rows(Path(path), {"asset", "date", "rate", "direction", "source"}):
        day = date.fromisoformat(r["date"])
        value = number(r["rate"])
        if value <= 0 or r["direction"] not in {"CAD_per_unit", "units_per_CAD"} or not r["source"]:
            raise ValueError(f"Invalid price or direction in price table row {line}")
        effective_for = date.fromisoformat(r.get("apply_on") or r["date"])
        if day != effective_for and not r.get("fallback_reason"):
            raise ValueError(f"Explain the fallback in price table row {line}")
        key = (r["asset"], effective_for.isoformat())
        if key in quotes:
            raise ValueError(f"Overlapping price observations for {key}")
        quotes[key] = r
    return quotes


def value(amount, asset, day, quotes):
    if asset == "CAD":
        return number(amount), {
            "rate": "1",
            "direction": "CAD_per_unit",
            "date": day,
            "source": "CAD denomination",
        }
    q = quotes.get((asset, day))
    if q is None:
        raise ValueError(f"Missing {asset}/CAD quote for {day}")
    factor = number(q["rate"])
    return (
        number(amount) * factor if q["direction"] == "CAD_per_unit" else number(amount) / factor
    ), dict(q)


def convert(legs, quotes):
    results = []
    for leg in legs:
        r = dict(
            leg, value_cad="", fee_cad="", value_quote=None, fee_quote=None, valuation_issues=[]
        )
        try:
            if r["amount"] != "":
                v, q = value(r["amount"], r["currency"], r["day"], quotes)
                r.update(value_cad=str(v), value_quote=q)
            elif r["kind"] in {"sell", "buy", "reward"}:
                v, q = value(r["units"], r["asset"], r["day"], quotes)
                r.update(value_cad=str(v), value_quote=q)
            elif r["kind"] not in {
                "review",
                "transfer-in",
                "transfer-out",
                "collateral-in",
                "collateral-out",
                "loan",
                "repayment",
                "unrealized",
            }:
                raise ValueError("Missing documented amount or opening cost")
        except ValueError as exc:
            r["valuation_issues"].append(str(exc))
        try:
            if number(r["fee"]) == 0:
                r["fee_cad"] = "0"
            else:
                f, q = value(r["fee"], r["fee_currency"], r["day"], quotes)
                r.update(fee_cad=str(f), fee_quote=q)
        except ValueError as exc:
            r["valuation_issues"].append(str(exc))
        results.append(r)
    return results
