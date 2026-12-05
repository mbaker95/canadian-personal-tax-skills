"""Build software-independent expectations from worksheets and verified slips."""

import hashlib
import json
from collections import Counter
from . import software_state
from .storage import case_root, year_dir, read_json, write_csv, write_json, file_digest

COLUMNS = ("id", "section", "field", "expected", "evidence", "role")

GENUTAX_SECTIONS = {
    "T4": (1, "Employment Income / T4 Slips"),
    "T4E": (2, "Employment Insurance Benefits / T4E"),
    "T4A(P)": (3, "Pension Income / CPP or QPP"),
    "T4A(OAS)": (3, "Pension Income / Old Age Security"),
    "T5": (4, "Investment Income / T5 Slips"),
    "T5008": (4, "Investment Income / T5008 Slips"),
}


def profile_rows(entries, profile):
    if profile != "genutax":
        return entries
    ordered = []
    for entry in entries:
        slip_type = entry["section"].removesuffix(" slips")
        if entry["role"] == "enter":
            position, section = GENUTAX_SECTIONS.get(slip_type, (5, entry["section"]))
        elif entry["role"] == "worksheet input":
            position, section = 6, entry["section"]
        else:
            position, section = (
                8,
                "Full copy for personal records / " + entry["section"],
            )
        ordered.append((position, dict(entry, section=section)))
    return [row for _, row in sorted(ordered, key=lambda pair: pair[0])]


def expected(folder):
    lines = read_json(folder / "lines.json")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Build and inspect the return worksheet first.")
    entries = []
    for slip in read_json(folder / "slips.json", []):
        if slip.get("status") != "verified":
            continue
        for box, value in sorted(slip["boxes"].items()):
            entries.append(
                dict(
                    id=f"slip/{slip['id']}/{box}",
                    section=f"{slip['type']} slips",
                    field=f"{slip['issuer']} box {box}",
                    expected=str(value),
                    evidence=",".join(slip["evidence_ids"]),
                    role="enter",
                )
            )
    supplements = read_json(folder / "software-inputs.json", [])
    for item in supplements:
        if (
            not isinstance(item, dict)
            or not all(
                isinstance(item.get(key), str) and item[key].strip()
                for key in ("id", "section", "field", "value")
            )
            or not isinstance(item.get("evidence_ids"), list)
            or not item["evidence_ids"]
        ):
            raise ValueError(
                "Each schedule input needs id, section, field, string value and evidence_ids."
            )
        entries.append(
            dict(
                id="schedule/" + item["id"],
                section=item["section"],
                field=item["field"],
                expected=item["value"],
                evidence=",".join(item["evidence_ids"]),
                role="worksheet input",
            )
        )
    for line in lines:
        if line.get("amount") is None:
            continue
        entries.append(
            dict(
                id=f"{line['form']}/{line['line']}",
                section=str(line["form"]),
                field=f"{line['line']} {line.get('label', '')}",
                expected=str(line["amount"]),
                evidence=",".join(line.get("evidence_ids", [])),
                role="verify",
            )
        )
    duplicates = [k for k, n in Counter(x["id"] for x in entries).items() if n > 1]
    if duplicates:
        raise ValueError(
            "Duplicate worksheet or slip identifiers: " + ", ".join(duplicates)
        )
    return entries


def fingerprint(entries):
    return hashlib.sha256(
        json.dumps(entries, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def prepare(args):
    root = case_root(args.case)
    folder = year_dir(root, args.year)
    entries = expected(folder)
    write_csv(folder / "entry-sheet.csv", profile_rows(entries, args.profile), COLUMNS)
    write_json(
        folder / "entry-sheet.json",
        {
            "profile": args.profile,
            "fingerprint": fingerprint(entries),
            "csv_hash": file_digest(folder / "entry-sheet.csv"),
        },
    )
    return {"rows": len(entries), "profile": args.profile, "path": "entry-sheet.csv"}


def year_args(p):
    p.add_argument("--case", required=True)
    p.add_argument("--year", required=True, type=int)


def register(subparsers):
    subs = subparsers.add_parser("software").add_subparsers(required=True)
    p = subs.add_parser("prepare-entry")
    year_args(p)
    p.add_argument("--profile", choices=["generic", "genutax"], default="generic")
    p.set_defaults(run=prepare)
    software_state.register(subs)
