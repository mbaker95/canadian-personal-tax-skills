"""Canonical, timezone-aware transaction legs. Numeric values remain decimal strings."""
import csv
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

KINDS = {
    "opening",
    "buy",
    "sell",
    "transfer-in",
    "transfer-out",
    "reward",
    "perp-close",
    "perp-open",
    "liquidation",
    "funding",
    "fee",
    "unrealized",
    "loan",
    "repayment",
    "collateral-in",
    "collateral-out",
    "cash",
    "review",
}
ACCOUNTS = {"taxable", "registered", "affiliated", "unknown"}
TREATMENTS = {"capital", "business", "pending"}
QUANTITY_KINDS = {"opening", "buy", "sell", "transfer-in", "transfer-out", "reward"}


def number(value, field="number"):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {field}: {value!r}") from exc
    if not d.is_finite():
        raise ValueError(f"{field} must be finite")
    return d


def rows(path, required):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        missing = set(required) - set(headers)
        if missing or len(set(headers)) != len(headers):
            raise ValueError(
                f"Unrecognized {path.name} columns; required {sorted(required)}, found {headers}"
            )
        for line, raw in enumerate(reader, 2):
            if None in raw or None in raw.values():
                raise ValueError(f"Malformed CSV record at row {line}")
            if any(raw.values()):
                yield line, {k: v.strip() for k, v in raw.items()}


def instant(value, source_zone):
    value = value.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        if not source_zone:
            raise ValueError("Naive timestamp; supply --source-zone from the export documentation")
        zone = ZoneInfo(source_zone)
        localized = dt.replace(tzinfo=zone)
        if localized.utcoffset() != dt.replace(tzinfo=zone, fold=1).utcoffset():
            raise ValueError(f"Ambiguous or nonexistent wall time {value}; provide UTC offset")
        dt = localized
    return dt.astimezone(timezone.utc).isoformat()


def leg(
    *,
    ref,
    time,
    account,
    account_type,
    asset,
    kind,
    units="",
    amount="",
    currency="CAD",
    fee="0",
    fee_currency="",
    link="",
    treatment="pending",
    note="",
    source_zone=None,
):
    if not ref or not account or not asset or kind not in KINDS:
        raise ValueError(f"Incomplete or unsupported transaction {ref!r}, kind {kind!r}")
    if account_type not in ACCOUNTS or treatment not in TREATMENTS:
        raise ValueError(f"Unsupported account type or treatment at {ref!r}")
    if kind in QUANTITY_KINDS and (units == "" or number(units, "units") <= 0):
        raise ValueError(f"Positive units required at {ref!r}")
    if units != "" and number(units, "units") < 0:
        raise ValueError(f"Negative units at {ref!r}; use kind for direction")
    if amount != "":
        v = number(amount, "gross amount")
        if kind in QUANTITY_KINDS and v < 0:
            raise ValueError(f"Negative consideration at {ref!r}")
    fee = str(fee or "0")
    if number(fee, "fee") < 0:
        raise ValueError(f"Handle rebates as separately evidenced events at {ref!r}")
    return dict(
        ref=str(ref),
        time=instant(time, source_zone),
        original_time=time,
        account=account,
        account_type=account_type,
        asset=asset,
        kind=kind,
        units=str(units),
        amount=str(amount),
        currency=currency,
        fee=fee,
        fee_currency=fee_currency or currency,
        link=link,
        treatment=treatment,
        note=note,
    )


def read(path, opts):
    for line, raw in rows(path, {"ref", "time", "asset", "kind", "units", "amount", "currency"}):
        kwargs = {
            k: raw[k] for k in ("ref", "time", "asset", "kind", "units", "amount", "currency")
        }
        for k in ("fee", "fee_currency", "link", "note"):
            if raw.get(k):
                kwargs[k] = raw[k]
        try:
            yield line, leg(
                **kwargs,
                account=opts.account,
                account_type=opts.account_type,
                treatment=raw.get("treatment") or opts.treatment,
                source_zone=opts.source_zone,
            )
        except ValueError as exc:
            raise ValueError(f"{path.name}, row {line}: {exc}") from exc


def stable_id(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()
