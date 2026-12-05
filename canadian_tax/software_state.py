"""Capture observations supplied by the computer-use operator."""

from decimal import Decimal, InvalidOperation
from .models import SoftwareCheckpoint
from .storage import case_root, year_dir, read_json, write_json, file_digest


def checkpoint(args):
    from .entry_sheet import expected, fingerprint

    folder = year_dir(case_root(args.case), args.year)
    if args.observed_year != args.year:
        raise ValueError("The visible return year differs from the intended year.")
    observations = read_json(args.observations)
    if not isinstance(observations, list) or not observations:
        raise ValueError("Supply observed rows as a nonempty JSON list.")
    for row in observations:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("id"), str)
            or not isinstance(row.get("value"), str)
        ):
            raise ValueError("Each observed row requires string id and value.")
    data: SoftwareCheckpoint = {
        "product": args.product,
        "version": args.version,
        "year": args.observed_year,
        "section": args.section,
        "after_reopen": args.after_reopen,
        "observations": observations,
        "fingerprint": fingerprint(expected(folder)),
    }
    write_json(folder / "checkpoint.json", data)
    return {"observations": len(observations), "after_reopen": args.after_reopen}


def equivalent(a, b):
    try:
        x, y = Decimal(a), Decimal(b)
        return x.is_finite() and y.is_finite() and x == y
    except (InvalidOperation, ValueError):
        return a == b


def discrepancies(folder):
    from .entry_sheet import expected, fingerprint

    rows = expected(folder)
    state = read_json(folder / "checkpoint.json", {})
    meta = read_json(folder / "entry-sheet.json", {})
    issues = []
    sheet = folder / "entry-sheet.csv"
    if (
        not sheet.is_file()
        or meta.get("fingerprint") != fingerprint(rows)
        or meta.get("csv_hash") != file_digest(sheet)
    ):
        issues.append("Create a current entry sheet.")
    if state.get("fingerprint") != fingerprint(rows) or state.get("year") != int(
        folder.name
    ):
        issues.append("Capture observations for this worksheet and year.")
    if not state.get("after_reopen"):
        issues.append("Save, reopen and observe the actual return.")
    observed = {}
    for row in state.get("observations", []):
        k = row["id"]
        if k in observed:
            issues.append("Duplicate software entry: " + k)
        observed[k] = row["value"]
    for row in rows:
        k = row["id"]
        if k not in observed:
            issues.append("Unverified software field: " + k)
        elif not equivalent(row["expected"], observed[k]):
            issues.append(f"{k}: worksheet {row['expected']}, software {observed[k]}")
    for k in sorted(observed.keys() - {row["id"] for row in rows}):
        issues.append("Unexpected software entry: " + k)
    return issues


def verify(args):
    return {"issues": discrepancies(year_dir(case_root(args.case), args.year))}


def register(subs):
    from .entry_sheet import year_args

    p = subs.add_parser("checkpoint")
    year_args(p)
    for opt in ("product", "version", "section", "observations"):
        p.add_argument("--" + opt, required=True)
    p.add_argument("--observed-year", required=True, type=int)
    p.add_argument("--after-reopen", action="store_true")
    p.set_defaults(run=checkpoint)
    p = subs.add_parser("verify")
    year_args(p)
    p.set_defaults(run=verify)
