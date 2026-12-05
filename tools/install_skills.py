"""Install the portable skills in a chosen agent skill directory."""

import argparse
from pathlib import Path
import shutil
import tempfile


def install(target, source):
    target = target.expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    skills = sorted(path.parent for path in (source / "skills").glob("*/SKILL.md"))
    if len(skills) != 7:
        raise ValueError("Expected the seven skill directories in this checkout.")
    if any((target / skill.name).exists() for skill in skills):
        raise ValueError(
            "An installed skill already exists. Choose an empty target or explicitly move the previous installation."
        )
    with tempfile.TemporaryDirectory(dir=target) as stage:
        staged = Path(stage)
        for skill in skills:
            folder = staged / skill.name
            shutil.copytree(skill, folder)
            entry = folder / "SKILL.md"
            body = entry.read_text(encoding="utf-8")
            if "../../docs/" in body:
                shutil.copytree(source / "docs", folder / "references")
                entry.write_text(
                    body.replace("../../docs/", "references/"), encoding="utf-8"
                )
        for skill in skills:
            (staged / skill.name).rename(target / skill.name)
    return len(skills)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, type=Path)
    args = parser.parse_args()
    print(
        f"Installed {install(args.target, Path(__file__).resolve().parents[1])} skills."
    )
