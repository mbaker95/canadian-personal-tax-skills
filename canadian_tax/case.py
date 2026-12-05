"""Initialize or resume without replacing prior decisions."""

from pathlib import Path
from .storage import SCHEMA_VERSION, private_path, case_root, read_json, write_json


def init(args):
    root = private_path(args.case)
    manifest = root / "case.json"
    if root.exists() and not manifest.exists() and any(root.iterdir()):
        raise ValueError("Choose an empty folder or an existing initialized case.")
    root.mkdir(parents=True, exist_ok=True)
    if manifest.exists():
        case_root(root)
    years = sorted(
        set(read_json(manifest, {}).get("years", [])) | set(args.years or [])
    )
    if any(y < 1900 or y > 2100 for y in years):
        raise ValueError("Enter four-digit tax years.")
    for year in years:
        folder = root / "years" / str(year)
        (folder / "inputs").mkdir(parents=True, exist_ok=True)
        if not (folder / "facts.json").exists():
            write_json(folder / "facts.json", {"year": year})
    if not (root / "questions.json").exists():
        write_json(root / "questions.json", [])
    write_json(manifest, {"schema_version": SCHEMA_VERSION, "years": years})
    return status(args)


def status(args):
    root = case_root(args.case)
    states = []
    for year in read_json(root / "case.json")["years"]:
        folder = root / "years" / str(year)
        checkpoint = read_json(folder / "checkpoint.json", {})
        open_items = []
        for stage in ("record", "investment", "return"):
            for issue in read_json(folder / f"{stage}-issues.json", []):
                if isinstance(issue, dict) and issue.get("status") in {
                    "answered",
                    "verified",
                    "resolved",
                }:
                    continue
                open_items.append({"stage": stage, "issue": issue})
        states.append(
            {
                "year": year,
                "artifacts": [
                    name
                    for name in (
                        "facts.json",
                        "evidence.csv",
                        "slips.json",
                        "lines.json",
                        "entry-sheet.csv",
                        "checkpoint.json",
                        "review.json",
                    )
                    if (folder / name).is_file()
                ],
                "checkpoint": {
                    key: checkpoint[key]
                    for key in ("product", "version", "section", "after_reopen")
                    if key in checkpoint
                },
                "open_items": open_items,
            }
        )
    return {"years": states, "questions": read_json(root / "questions.json", [])}


def register(subparsers):
    subs = subparsers.add_parser("case").add_subparsers(required=True)
    for command, func in [("init", init), ("resume", status), ("status", status)]:
        p = subs.add_parser(command)
        p.add_argument("--case", required=True, type=Path)
        if command == "init":
            p.add_argument("--years", type=int, nargs="+")
        p.set_defaults(run=func)
