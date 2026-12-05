"""Case-level investment import and replay commands."""
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import capital, fx, investment_summary, superficial_losses, trading_activity, transfers
from .readers import generic_csv, hyperliquid, kraken, wealthsimple
from .storage import case_root, file_digest, read_json, write_json, year_dir

READERS = {
    "generic": generic_csv,
    "wealthsimple": wealthsimple,
    "kraken": kraken,
    "hyperliquid": hyperliquid,
}


def invalidate(root):
    for year in read_json(root / "case.json")["years"]:
        write_json(
            year_dir(root, year) / "investment-issues.json",
            [
                {
                    "ref": str(year),
                    "issue": "Investment inputs changed; rerun invest summarize for this year",
                }
            ],
        )


def ingest(args):
    root = case_root(args.case)
    path = Path(args.file)
    digest = file_digest(path)
    database = root / "investments" / "imports.json"
    state = read_json(database, {"sources": {}, "legs": {}})
    settings = {
        "account": args.account,
        "account_type": args.account_type,
        "source_zone": args.source_zone,
        "tax_zone": args.tax_zone,
        "reader": args.reader,
        "treatment": args.treatment,
    }
    try:
        zone = ZoneInfo(args.tax_zone)
        if args.source_zone:
            ZoneInfo(args.source_zone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(
            "Unknown IANA time zone; on Windows install tzdata or use a zone available locally"
        ) from exc
    prior = state["sources"].get(digest)
    if prior:
        if prior["settings"] != settings:
            raise ValueError(
                "These identical file bytes were already imported with different settings; reconcile the source before reimport"
            )
        return {"status": "already imported", "source_sha256": digest, "rows": prior["count"]}
    if digest in state.get("superseded", {}):
        raise ValueError(
            "This exact source was archived as superseded; use the current issuer record"
        )
    if args.supersedes:
        old = state["sources"].get(args.supersedes)
        if not old or old["settings"] != settings:
            raise ValueError(
                "--supersedes requires an active source digest with the same account and import settings"
            )
        # Only mutate in-memory state until the replacement has passed all checks.
        archive = {"source": old, "replaced_by": digest, "legs": {}}
        for rid, record in list(state["legs"].items()):
            kept = [s for s in record["sources"] if s["file_sha256"] != args.supersedes]
            if len(kept) == len(record["sources"]):
                continue
            archive["legs"][rid] = {
                **record,
                "sources": [s for s in record["sources"] if s["file_sha256"] == args.supersedes],
            }
            if kept:
                record["sources"] = kept
            else:
                del state["legs"][rid]
        state.setdefault("superseded", {})[args.supersedes] = archive
        del state["sources"][args.supersedes]
    account_types = {
        v["settings"]["account_type"]
        for v in state["sources"].values()
        if v["settings"]["account"] == args.account
    }
    if account_types and account_types != {args.account_type}:
        raise ValueError("Account alias has conflicting registered/account status")
    count = 0
    for row, leg in READERS[args.reader].read(path, args):
        rid = generic_csv.stable_id(args.reader, args.account, leg["ref"])
        leg.update(
            id=rid,
            reader=args.reader,
            day=datetime.fromisoformat(leg["time"]).astimezone(zone).date().isoformat(),
        )
        source = {"file_sha256": digest, "row": row}
        old = state["legs"].get(rid)
        if old:
            if {k: v for k, v in old.items() if k != "sources"} != leg:
                raise ValueError(
                    f"Conflicting entries for {leg['ref']}; resolve source disagreement before importing"
                )
            if any(s["file_sha256"] == digest for s in old["sources"]):
                raise ValueError(
                    f"Duplicate record ID in a single file: {leg['ref']}; verify unique fills"
                )
            old["sources"].append(source)
        else:
            leg["sources"] = [source]
            state["legs"][rid] = leg
        count += 1
    if not count:
        raise ValueError(
            "No transaction rows found; verify the export or confirm no activity in case controls"
        )
    covered = [
        v["day"]
        for v in state["legs"].values()
        if any(s["file_sha256"] == digest for s in v["sources"])
    ]
    state["sources"][digest] = {
        "filename": path.name,
        "count": count,
        "settings": settings,
        "actual_first": min(covered),
        "actual_last": max(covered),
    }
    invalidate(root)
    write_json(database, state)
    return {
        "status": "imported",
        "source_sha256": digest,
        "rows": count,
        "actual_first": min(covered),
        "actual_last": max(covered),
    }


def validate_controls(data):
    allowed = {
        "owned_accounts",
        "coverage_start",
        "coverage_end",
        "affiliates_and_rights_checked",
        "opening_positions_verified",
        "trade_history_verified",
        "confirmed_no_activity_years",
        "evidence",
        "treatments",
        "derivative_terms",
    }
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError("Invalid investment controls; see docs/investments.md")
    for key in ("coverage_start", "coverage_end"):
        if key in data:
            if not isinstance(data[key], str):
                raise ValueError(f"Expected YYYY-MM-DD for {key}")
            date.fromisoformat(data[key])
    if data.get("coverage_start", "") > data.get("coverage_end", "9999"):
        raise ValueError("Coverage end precedes start")
    for key in (
        "affiliates_and_rights_checked",
        "opening_positions_verified",
        "trade_history_verified",
    ):
        if key in data and type(data[key]) is not bool:
            raise ValueError(f"Expected true or false for {key}")
    for key in ("owned_accounts", "confirmed_no_activity_years", "evidence"):
        if key in data and (
            not isinstance(data[key], list)
            or any(not isinstance(i, str) or not i for i in data[key])
        ):
            raise ValueError(f"Expected a list of nonempty strings in {key}")
    if any(
        not (e.isdecimal() and len(e) == 4) for e in data.get("confirmed_no_activity_years", [])
    ):
        raise ValueError("List tax years as four-digit strings")
    if data and not data.get("evidence"):
        raise ValueError(
            "Controls require at least one evidence or dated taxpayer decision reference"
        )
    decisions = data.get("treatments", [])
    if not isinstance(decisions, list):
        raise ValueError("treatments must be a list of source decisions")
    used = set()
    for d in decisions:
        if not isinstance(d, dict) or d.get("treatment") not in {"business", "capital"}:
            raise ValueError("Each treatment decision needs business or capital treatment")
        keys = ("account", "ref", "evidence")
        if any(not isinstance(d.get(k), str) or not d[k].strip() for k in keys):
            raise ValueError("Each treatment decision needs account, ref and evidence")
        key = d["account"], d["ref"]
        if key in used:
            raise ValueError("Duplicate treatment decision")
        used.add(key)
    terms = data.get("derivative_terms", {})
    if not isinstance(terms, dict):
        raise ValueError("derivative_terms must map each account to settlement facts")
    for account, term in terms.items():
        if (
            not account
            or not isinstance(term, dict)
            or term.get("reported_pnl") not in {"gross_before_fee", "net_after_fee"}
        ):
            raise ValueError(
                "Derivative terms require an evidenced gross_before_fee or net_after_fee convention"
            )
        if any(
            not isinstance(term.get(k), str) or not term[k].strip()
            for k in ("settlement_currency", "evidence")
        ):
            raise ValueError("Derivative terms need settlement_currency and evidence")
    return data


def resolve_decisions(raw, controls):
    """Apply evidenced decisions to derived workpapers while leaving imported rows intact."""
    by_key = {}
    result = [dict(r) for r in raw]
    for r in result:
        by_key.setdefault((r["account"], r["ref"]), []).append(r)
    for decision in controls.get("treatments", []):
        matches = by_key.get((decision["account"], decision["ref"]), [])
        if len(matches) != 1:
            raise ValueError(
                f"Treatment decision must match one record: {decision['account']} / {decision['ref']}"
            )
        matches[0].update(treatment=decision["treatment"], treatment_evidence=decision["evidence"])
    for r in result:
        if r["kind"] in {"perp-close", "perp-open", "liquidation", "funding"}:
            term = controls.get("derivative_terms", {}).get(r["account"])
            if term:
                r["derivative_terms"] = term
                if r.get("reader") == "hyperliquid" and r["kind"] != "funding":
                    r["currency"] = term["settlement_currency"]
                elif r["currency"] != term["settlement_currency"]:
                    r["terms_issue"] = "Source cash currency conflicts with chosen settlement terms"
    return result


def replay(args):
    root = case_root(args.case)
    base = root / "investments"
    state = read_json(base / "imports.json", {"legs": {}})
    raw = sorted(state["legs"].values(), key=lambda r: (r["time"], r["kind"] != "opening", r["id"]))
    controls = read_json(base / "controls.json", {})
    if args.controls:
        new = validate_controls(read_json(Path(args.controls)))
        resolve_decisions(raw, new)
        if new != controls:
            invalidate(root)
            write_json(base / "controls.json", new)
        controls = new
    elif controls:
        validate_controls(controls)
    raw = resolve_decisions(raw, controls)
    saved_rates = read_json(base / "rates.json", [])
    if args.rates:
        quotes = fx.load_quotes(args.rates)
        updated = [dict(asset=k[0], for_day=k[1], quote=v) for k, v in sorted(quotes.items())]
        if updated != saved_rates:
            invalidate(root)
            write_json(base / "rates.json", updated)
    else:
        quotes = {(row["asset"], row["for_day"]): row["quote"] for row in saved_rates}
    if args.action == "summarize":
        year_dir(root, args.year)
        res = investment_summary.build(root, raw, controls, quotes, args.year)
        return {
            k: res[k]
            for k in ("year", "status", "gross_gain_before_review", "rounding", "exceptions")
        }
    valued = fx.convert(raw, quotes)
    if args.action == "convert-cad":
        name, result = "valuations", valued
    else:
        matched = transfers.match(valued, set(controls.get("owned_accounts", [])))
        if args.action == "match-transfers":
            name, result = "transfers", matched
        elif args.action == "summarize-trading":
            name, result = "trading", trading_activity.summarize(valued)
        else:
            cap = capital.calculate(valued, matched["confirmed_ids"])
            if args.action == "calculate-capital":
                name, result = "capital", cap
            else:
                name, result = "superficial", superficial_losses.screen(
                    valued, cap["dispositions"], controls
                )
    write_json(base / (name + ".json"), result)
    return {"workpaper": f"investments/{name}.json", "records": len(raw)}


def register(subparsers):
    commands = subparsers.add_parser(
        "invest", help="Reconcile investment records in CAD"
    ).add_subparsers(dest="action", required=True)
    p = commands.add_parser("import")
    p.add_argument("--case", required=True)
    p.add_argument("--reader", choices=sorted(READERS), required=True)
    p.add_argument("--file", required=True)
    p.add_argument(
        "--supersedes",
        help="Active source SHA-256 replaced by this corrected complete export; retains prior evidence",
    )
    p.add_argument(
        "--account", required=True, help="Private, stable alias for this specific account"
    )
    p.add_argument("--account-type", choices=sorted(generic_csv.ACCOUNTS), required=True)
    p.add_argument("--source-zone", help="Documented IANA source timezone for naive timestamps")
    p.add_argument("--tax-zone", required=True, help="Taxpayer's IANA timezone for reporting dates")
    p.add_argument("--treatment", choices=sorted(generic_csv.TREATMENTS), default="pending")
    p.set_defaults(run=ingest)
    for name in (
        "convert-cad",
        "match-transfers",
        "calculate-capital",
        "screen-losses",
        "summarize-trading",
        "summarize",
    ):
        p = commands.add_parser(name)
        p.add_argument("--case", required=True)
        p.add_argument("--rates", help="Dated, cited CAD price CSV to save in the case")
        p.add_argument(
            "--controls", help="Confirmed coverage and ownership JSON to save in the case"
        )
        if name == "summarize":
            p.add_argument("--year", type=int, required=True)
        p.set_defaults(run=replay)
