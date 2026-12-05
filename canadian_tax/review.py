"""Review the evidence chain, dated inputs and the saved software observations."""

import csv
from . import report
from .models import ReviewIssue
from .entry_sheet import year_args
from .software_state import discrepancies
from .storage import case_root, year_dir, read_json, write_json, file_digest


def relative_hashes(folder):
    """Hashes exclude generated review outputs; raw inputs participate in staleness."""
    names = (
        "facts.json",
        "evidence.csv",
        "slips.json",
        "lines.json",
        "return-issues.json",
        "investment-issues.json",
        "record-issues.json",
        "entry-sheet.json",
        "entry-sheet.csv",
        "checkpoint.json",
    )
    paths = [folder / name for name in names]
    paths.extend((folder / "inputs").rglob("*"))
    return {
        p.relative_to(folder).as_posix(): file_digest(p)
        for p in sorted(paths)
        if p.is_file()
    }


def evaluate(root, year):
    folder = year_dir(root, year)
    findings: list[ReviewIssue] = []

    def flag(kind, detail):
        findings.append({"kind": kind, "detail": detail})

    def pending(value):
        return not isinstance(value, dict) or value.get("status") not in {
            "resolved",
            "answered",
            "verified",
        }

    for name in ("record-issues", "return-issues", "investment-issues"):
        for item in read_json(folder / (name + ".json"), []):
            if pending(item):
                flag(name, item)
    for question in read_json(root / "questions.json", []):
        if pending(question) and (
            not isinstance(question, dict) or question.get("year") in (None, year)
        ):
            flag("taxpayer-question", question)
    facts = read_json(folder / "facts.json", {})
    if not facts.get("jurisdiction"):
        flag("intake", "Confirm the applicable jurisdiction for this year.")
    lines = read_json(folder / "lines.json", [])
    if lines:
        from .worksheets import current_inputs

        if read_json(folder / "worksheet-inputs.json", {}) != current_inputs(folder):
            flag(
                "worksheet",
                "Source facts or prior-year balances changed. Rebuild and recheck this worksheet.",
            )
    if not lines:
        flag("worksheet", "Build and verify this year's worksheet.")
    evidence_file = folder / "evidence.csv"
    evidence = set()
    if evidence_file.is_file():
        indexed = {}
        with evidence_file.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                evidence.add(row.get("id") or row.get("evidence_id"))
                indexed[row.get("path")] = row.get("sha256")
        actual = {
            p.relative_to(folder).as_posix(): file_digest(p)
            for p in (folder / "inputs").rglob("*")
            if p.is_file()
        }
        if indexed != actual:
            flag("records", "Input files changed since the last evidence inventory.")
    else:
        flag(
            "records",
            "Complete the evidence inventory, including a confirmed empty inventory.",
        )
    for slip in read_json(folder / "slips.json", []):
        refs = slip.get("evidence_ids", [])
        if not refs or set(refs) - evidence:
            flag(
                "evidence",
                "Slip evidence missing from inventory: " + str(slip.get("id")),
            )
    fact_refs = set(facts.get("evidence_ids", []))
    registered_refs = read_json(folder / "fact-evidence.json", {})
    if isinstance(registered_refs, dict):
        fact_refs.update(key for key, locator in registered_refs.items() if locator)
    for line in lines:
        label = f"{line.get('form')} {line.get('line')}"
        refs = set(line.get("evidence_ids", []))
        if not refs or refs - (evidence | fact_refs):
            flag("evidence", label + " has an unresolved evidence reference.")
        if line.get("status") not in {"verified", "calculated", "supported"}:
            flag("worksheet", label + " requires review.")
        if not line.get("source"):
            flag("source", label + " lacks a governing source.")
    final_lines = {"T1": {"48400", "48500"}, "TP-1": {"478", "479"}}
    settlements = [
        row for row in lines
        if str(row.get("line")) in final_lines.get(row.get("form"), ())
        and row.get("amount") is not None
    ]
    if not any(row["form"] == "T1" for row in settlements):
        flag("result", "Federal refund or balance has not been established.")
    if facts.get("jurisdiction") == "QC" and not any(
        row["form"] == "TP-1" for row in settlements
    ):
        flag("result", "Check the separate Quebec refund or balance.")
    if (
        facts.get("investment_activity") is True
        and not (folder / "investment-issues.json").is_file()
    ):
        flag("investments", "Complete the investment reconciliation.")
    checks = read_json(folder / "review-checks.json", {})
    required = (
        "identity_and_address",
        "elections",
        "residence",
        "slips_and_other_income",
        "credits_and_withholding",
        "carryforwards",
        "software_preview",
    )
    for name in required:
        check = checks.get(name, {})
        if not (
            isinstance(check, dict)
            and check.get("status") == "verified"
            and check.get("reference")
        ):
            flag(
                "independent-check",
                name.replace("_", " ")
                + ": record a verified private source or preview reference.",
            )
    if lines:
        for issue in discrepancies(folder):
            flag("software", issue)
    return {
        "year": year,
        "status": "review_items" if findings else "ready_for_taxpayer_review",
        "issues": findings,
        "amounts": [
            {"form": r["form"], "line": r["line"], "amount": r["amount"]}
            for r in settlements
        ],
        "input_hashes": relative_hashes(folder),
    }


def run(args):
    root = case_root(args.case)
    result = evaluate(root, args.year)
    write_json(year_dir(root, args.year) / "review.json", result)
    return {"year": args.year, "status": result["status"], "issues": result["issues"]}


def register(subparsers):
    subs = subparsers.add_parser("review").add_subparsers(required=True)
    p = subs.add_parser("run")
    year_args(p)
    p.set_defaults(run=run)
    p = subs.add_parser("export")
    p.add_argument("--case", required=True)
    p.add_argument("--pdf", action="store_true")
    p.set_defaults(run=report.export)
