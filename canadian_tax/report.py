"""Generate the private review packet from current workpapers."""

from html import escape
import re
from .storage import atomic_file, case_root, read_json, year_dir


def compact(value):
    if isinstance(value, dict):
        for name in ("message", "detail", "issue", "reason", "question", "code"):
            if value.get(name):
                return redact(str(value[name]))
        return "See private review details."
    return redact(str(value))


def redact(value):
    value = re.sub(
        r"(?<!\d)\d{3}[- ]?\d{3}[- ]?\d{3}(?!\d)", "[private identifier]", value
    )
    return re.sub(r"(?i)0x[a-f0-9]{40}\b", "[private address]", value)


def export(args):
    from .review import evaluate

    root = case_root(args.case)
    body = [
        "# Canadian personal tax review",
        "",
        "Private draft. Amounts are in Canadian dollars.",
        "",
    ]
    for year in read_json(root / "case.json")["years"]:
        folder = year_dir(root, year)
        r = evaluate(root, year)
        body.extend(
            [f"## {year}", "", r["status"].replace("_", " ").capitalize() + ".", ""]
        )
        for row in r["amounts"]:
            label = (
                "estimated refund"
                if str(row["line"]) in {"48400", "478"}
                else "estimated balance owing"
            )
            body.append(
                f"- {row['form']} {label}: CAD {row['amount']} (line {row['line']})."
            )
        fields = []
        checks = []
        for issue in r["issues"]:
            if issue["kind"] == "software" and str(issue["detail"]).startswith(
                "Unverified software field:"
            ):
                fields.append(issue)
                continue
            if issue["kind"] == "independent-check":
                checks.append(str(issue["detail"]).split(":")[0])
                continue
            body.append("- " + issue["kind"] + " — " + compact(issue["detail"]))
        if fields:
            body.append(
                f"- Compare {len(fields)} remaining fields against the reopened return. See entry-sheet.csv."
            )
        if checks:
            body.append("- Confirm these review items: " + ", ".join(checks) + ".")
        if not r["amounts"]:
            body.append("A verified refund or balance is pending.")
        benefits = read_json(folder / "benefits.json", {})
        if benefits:
            body.extend(["", "Separate benefit estimate", ""])
            for k in (
                "program",
                "status",
                "payment_from",
                "payment_to",
                "annual_entitlement",
                "verified_paid",
                "estimated_remaining",
            ):
                if benefits.get(k) is not None:
                    body.append("- " + k.replace("_", " ") + ": " + str(benefits[k]))
        body.extend(
            [
                "",
                f"Workpapers: years/{year}/. Source inventory: years/{year}/evidence.csv.",
                f"Originals: years/{year}/inputs/. Decisions: questions.json and years/{year}/review-checks.json.",
                "",
            ]
        )
    with atomic_file(root / "review.md") as f:
        f.write("\n".join(body) + "\n")
    if args.pdf:
        try:
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        except ImportError as exc:
            raise ValueError("Install the pdf extra to export review.pdf.") from exc
        styles = getSampleStyleSheet()
        story = []
        for line in body:
            if not line:
                story.append(Spacer(1, 7))
            else:
                style = (
                    "Title"
                    if line.startswith("# ")
                    else "Heading2"
                    if line.startswith("## ")
                    else "BodyText"
                )
                story.append(Paragraph(escape(line.lstrip("# ")), styles[style]))
        with atomic_file(root / "review.pdf", binary=True) as f:
            SimpleDocTemplate(f, title="Canadian personal tax review").build(story)
    return {"markdown": "review.md", "pdf": "review.pdf" if args.pdf else None}
