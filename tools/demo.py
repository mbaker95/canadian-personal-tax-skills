"""Walk the synthetic two-year example through the public CLI."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    args = parser.parse_args()
    target = args.case.expanduser().resolve()
    if target.exists() and any(target.iterdir()):
        parser.error("Use a fresh empty practice directory.")
    source = Path(__file__).resolve().parents[1] / "examples" / "first-return"

    def run(*words):
        subprocess.run(
            [sys.executable, "-m", "canadian_tax", *words, "--case", str(target)],
            check=True,
        )

    run("case", "init", "--years", "2024", "2025")
    for year in ("2024", "2025"):
        shutil.copytree(source / year, target / "years" / year, dirs_exist_ok=True)
        for group, action in (
            ("resources", "resolve"),
            ("records", "index"),
            ("records", "extract-slips"),
            ("records", "reconcile-slips"),
            ("return", "build"),
            ("return", "estimate-benefits"),
            ("software", "prepare-entry"),
            ("review", "run"),
        ):
            extra = ["--jurisdiction", "BC"] if group == "resources" else []
            run(group, action, "--year", year, *extra)
    run("review", "export")


if __name__ == "__main__":
    main()
