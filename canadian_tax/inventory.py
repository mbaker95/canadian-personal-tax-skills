"""Index evidence bytes and observed export coverage in a private case."""
import csv
import os
import re
from datetime import datetime
from pathlib import Path

from .storage import case_root, file_digest, read_json, write_csv, write_json, year_dir


COLUMNS = ("id", "path", "sha256", "size_bytes", "format", "duplicate_of",
           "claimed_from", "claimed_to", "observed_from", "observed_to",
           "date_column", "rows", "coverage_note")
DATE_COLUMNS = ("transaction date", "trade date", "date", "time", "timestamp",
                "executed at", "settlement date")


def folder_for(args):
    return year_dir(case_root(args.case), args.year)


def input_files(folder):
    base = folder / "inputs"
    if not base.is_dir() or base.resolve() != base:
        raise ValueError("Expected an existing private inputs directory.")
    for root, dirs, files in os.walk(base, followlinks=False):
        here = Path(root)
        dirs[:] = sorted(d for d in dirs if (here / d).resolve() == here / d)
        for name in sorted(files):
            path = here / name
            if path.is_file() and path.resolve() == path:
                yield path


def parse_date(value):
    value = (value or "").strip()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def normalized_header(value):
    return " ".join(value.strip().lower().replace("_", " ").split())


def csv_coverage(path):
    result = {"coverage_note": "No supported transaction-date column."}
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            fields = {normalized_header(k): k for k in reader.fieldnames or []}
            column = next((fields[k] for k in DATE_COLUMNS if k in fields), None)
            if column is None:
                return result
            earliest = latest = None
            rows = invalid = 0
            for row in reader:
                rows += 1
                stamp = parse_date(row.get(column))
                if stamp is None:
                    invalid += 1
                else:
                    earliest = min(stamp, earliest) if earliest else stamp
                    latest = max(stamp, latest) if latest else stamp
            return {"date_column": column, "rows": rows,
                    "observed_from": str(earliest or ""), "observed_to": str(latest or ""),
                    "coverage_note": f"Observed row dates only. {invalid} undated or unparsed row(s)."}
    except (csv.Error, UnicodeError):
        return {"coverage_note": "CSV encoding or layout needs review."}


def collect(folder):
    rows, primary = [], {}
    for path in input_files(folder):
        digest = file_digest(path)
        relative = path.relative_to(folder).as_posix()
        claims = re.findall(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", path.stem)
        claims = [value for value in claims if parse_date(value)]
        row = dict.fromkeys(COLUMNS, "")
        row.update(id="E-" + digest, path=relative, sha256=digest,
                   size_bytes=path.stat().st_size, format=path.suffix.lower().lstrip("."),
                   duplicate_of=primary.get(digest, ""), claimed_from=claims[0] if len(claims) >= 2 else "",
                   claimed_to=claims[-1] if len(claims) >= 2 else "")
        primary.setdefault(digest, relative)
        if row["format"] == "csv":
            row.update(csv_coverage(path))
        rows.append(row)
    return rows


def snapshot(rows):
    return {row["path"]: row["sha256"] for row in rows}


def issue(kind, detail, **metadata):
    return {"kind": kind, "detail": detail, **metadata}


def invalidate(folder, detail):
    write_json(folder / "record-issues.json", [issue("records-pending", detail)])
    write_json(folder / "slips.json", [])


def index(args):
    folder = folder_for(args)
    rows = collect(folder)
    path = folder / "evidence-history.json"
    history = read_json(path, [])
    state = snapshot(rows)
    if not history or history[-1] != state:
        invalidate(folder, "Evidence inventory changed. Extract and reconcile available records.")
        write_json(path, history + [state])
    write_csv(folder / "evidence.csv", rows, COLUMNS)
    return {"files": len(rows), "unique_files": len(set(state.values()))}


def indexed_rows(folder):
    path = folder / "evidence.csv"
    if not path.exists():
        raise ValueError("Run records index first.")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    actual = {p.relative_to(folder).as_posix(): file_digest(p) for p in input_files(folder)}
    if snapshot(rows) != actual:
        invalidate(folder, "An input was added, removed or changed after indexing.")
        raise ValueError("Evidence changed. Run records index, extract-slips and reconcile-slips.")
    return [row for row in rows if not row["duplicate_of"]]


def register(subparsers):
    from .extract_slips import extract
    from .reconcile_slips import reconcile
    commands = subparsers.add_parser("records").add_subparsers(required=True)
    for name, handler in (("index", index), ("extract-slips", extract),
                          ("reconcile-slips", reconcile)):
        parser = commands.add_parser(name)
        parser.add_argument("--case", required=True, type=Path)
        parser.add_argument("--year", required=True, type=int)
        if name == "reconcile-slips":
            parser.add_argument("--confirmations", type=Path)
        parser.set_defaults(run=handler)
