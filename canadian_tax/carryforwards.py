"""Reconcile post-2000 net capital loss balances, in inclusion-adjusted dollars."""
from decimal import Decimal
from hashlib import sha256
import json

from .benefits import cents, number
from .storage import case_root, read_json, write_json, year_dir


def calculate(root, through):
    """A CRA opening balance supersedes a draft closing balance. Never assume an unknown opening."""
    years = sorted(y for y in read_json(root / "case.json")["years"] if y <= through)
    rows = []
    prior_close = None
    prior_year = None
    for year in years:
        folder = year_dir(root, year)
        facts = read_json(folder / "facts.json", {})
        item = facts.get("net_capital_loss")
        if item is None:
            prior_close = None
            prior_year = year
            continue
        evidence = item.get("evidence_ids", [])
        if not evidence or not isinstance(evidence, list):
            raise ValueError(
                f"{year}: provide the loss schedule or assessment evidence IDs."
            )
        if item.get("same_inclusion_rate") is not True:
            raise ValueError(
                f"{year}: verify loss vintages, inclusion rates and special rules before rolling the balance."
            )
        if "assessed_opening" in item:
            opening = number(item["assessed_opening"])
            origin = "assessed"
        elif "confirmed_opening" in item:
            opening = number(item["confirmed_opening"])
            origin = "taxpayer-confirmed"
        elif prior_year == year - 1 and prior_close is not None:
            opening = prior_close
            origin = "unassessed-prior-draft"
        else:
            raise ValueError(
                f"{year}: opening balance unknown; obtain an assessment or reconstruct the intervening years."
            )
        required = {"new_loss", "taxable_gains", "claim", "carryback"}
        if required - item.keys():
            raise ValueError(
                f"{year}: supply a complete loss movement including confirmed zeros."
            )
        new, gain, use, back = (
            number(item[k]) for k in ("new_loss", "taxable_gains", "claim", "carryback")
        )
        if (
            min(opening, new, gain, use, back) < 0
            or use > min(opening, gain)
            or back > new
        ):
            raise ValueError(
                f"{year}: loss use exceeds the available gain or the loss balance."
            )
        if new and gain:
            raise ValueError(
                f"{year}: reconcile net current-year gains and losses first."
            )
        destinations = item.get("carryback_targets", [])
        allocated = Decimal(0)
        seen = set()
        for target in destinations:
            target_year = target["year"]
            allocation = number(target["amount"])
            if (
                target_year not in range(year - 3, year)
                or target_year in seen
                or not target.get("evidence_ids")
                or not 0 < allocation <= number(target["remaining_taxable_gains"])
            ):
                raise ValueError(
                    f"{year}: verify each carryback destination year, eligible gains and supporting evidence."
                )
            seen.add(target_year)
            allocated += allocation
        if allocated != back:
            raise ValueError(
                f"{year}: the carryback election must match eligible amounts allocated to the three preceding years."
            )
        prior_close = opening - use + new - back
        row = {
            "year": year,
            "assessed_opening": cents(opening) if origin == "assessed" else None,
            "opening": cents(opening),
            "basis": origin,
            "new_loss": cents(new),
            "taxable_gains": cents(gain),
            "used_line_25300": cents(use),
            "carryback": cents(back),
            "carryback_targets": destinations,
            "closing": cents(prior_close),
            "evidence_ids": evidence,
        }
        rows.append(row)
        prior_year = year
    return rows


def digest(row):
    return sha256(
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def run(args):
    root = case_root(args.case)
    year_dir(root, args.year)
    rows = calculate(root, args.year)
    ledger = root / "net-capital-losses.json"
    existing = read_json(ledger, [])
    # Keep separately prepared later years and mark dependents as stale.
    before = [row for row in existing if row["year"] <= args.year]
    later = [row for row in existing if row["year"] > args.year]
    if before != rows:
        later = [dict(row, status="recalculate") for row in later]
    write_json(ledger, rows + later)
    by_year = {row["year"]: row for row in rows}
    for year in read_json(root / "case.json")["years"]:
        folder = year_dir(root, year)
        meta = read_json(folder / "worksheet-state.json", {})
        if not meta:
            continue
        if (
            year <= args.year and meta.get("loss_digest") != digest(by_year.get(year))
        ) or (year > args.year and before != rows):
            issues = read_json(folder / "return-issues.json", [])
            warning = {
                "kind": "stale-loss",
                "detail": "Rebuild this year's worksheet after verifying upstream loss changes.",
            }
            if warning not in issues:
                write_json(folder / "return-issues.json", issues + [warning])
    return rows
