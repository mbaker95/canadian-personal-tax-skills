"""Build a synthetic 2025 adult reference case. Run from the repository root."""
import argparse
import csv
from decimal import Decimal
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from canadian_tax import case, inventory, worksheets
from canadian_tax.storage import private_path, read_json, write_json

RQ = "https://www.revenuquebec.ca/en/online-services/forms-and-publications/current-details/tp-1/"
CRA_FORM = "https://www.canada.ca/content/dam/cra-arc/formspubs/pbg/{0}/{0}-25e.pdf"


def references():
    with (HERE / "reference.csv").open(encoding="utf-8", newline="") as stream:
        return {r["jurisdiction"]: r for r in csv.DictReader(stream)}


def reviewed_credits(region, income):
    # Exact to this fixture. No other refundable conditions apply.
    if region == "BC":
        return Decimal(75)
    if region == "MB":
        return Decimal(195) - income * Decimal(".01")
    if region == "NT":
        basic = income * Decimal(".026")
        return basic + max(Decimal(0), Decimal(350) - basic)
    if region == "NU":
        return income * Decimal(".02")
    return Decimal(0)


def build_case(target, region):
    row = references()[region]
    target = private_path(target)
    if target.exists() and any(target.iterdir()):
        raise ValueError("Choose an empty folder to protect existing case records.")
    args = SimpleNamespace(case=target, year=2025, years=[2025])
    case.init(args)
    folder = target / "years" / "2025"
    inputs = folder / "inputs"
    for input_name in ("household.json", "bank-slip.json"):
        shutil.copyfile(HERE / input_name, inputs / input_name)
    facts = read_json(inputs / "household.json")
    slip = read_json(inputs / "bank-slip.json")
    income = Decimal(slip["boxes"]["13"])
    rate = Decimal(row["first_rate"]) / 100
    bpa = Decimal(row["basic_personal"])
    basic_federal = max(0, income * Decimal(".145") - Decimal(16129) * Decimal(".145"))
    regional_tax = max(0, income * rate - bpa * rate)
    credits = reviewed_credits(region, income)
    payable = basic_federal + (regional_tax if region != "QC" else 0)
    t1_id = (
        "5000"
        if region in {"MB", "NB", "NS", "PE", "SK"}
        else (row["form_id"] or "5005")
    )
    federal_source = CRA_FORM.format(t1_id + "-r")
    regional_source = RQ if region == "QC" else CRA_FORM.format(row["form_id"] + "-c")
    credit_source = (
        CRA_FORM.format(row["form_id"] + "-tc")
        if region in {"BC", "MB", "NT", "NU"}
        else regional_source
    )
    source_record = {
        "jurisdiction": region,
        "year": 2025,
        "federal_source": federal_source,
        "regional_source": regional_source,
        "credit_source": credit_source,
        "federal_basic_amount": 16129,
        "regional_basic_amount": str(bpa),
        "regional_first_rate_percent": row["first_rate"],
        "net_federal_tax": str(basic_federal),
        "regional_tax_after_personal_credit": str(regional_tax),
        "regional_refundable_credits": str(credits),
        "method": "See docs/national-baseline.md for the selected annual forms and non-applicable claims.",
    }
    write_json(inputs / "reviewed-annual-forms.json", source_record)
    inventory.index(args)
    evidence = {Path(r["path"]).name: r["id"] for r in inventory.indexed_rows(folder)}
    refs = list(evidence.values())
    facts.update(
        jurisdiction=region,
        evidence_ids=[evidence["household.json"]],
        northern_deduction_checked=region in {"NT", "NU", "YT"},
        quebec_return_and_abatement_checked=region == "QC",
    )
    slip.update(status="verified", evidence_ids=[evidence["bank-slip.json"]])
    manual = []

    def verify(form, line, label, amount, source):
        manual.append(
            dict(
                form=form,
                line=line,
                label=label,
                amount=f"{amount:.2f}",
                evidence_ids=refs,
                source=source,
                status="verified",
            )
        )

    verify("T1", "43500", "Total payable", payable, federal_source)
    verify("T1", "48200", "Total credits", credits, credit_source)
    if credits:
        verify(
            region + "479",
            {"BC": "45", "MB": "81", "NT": "21", "NU": "21"}[region],
            "Refundable credits transferred to T1 line 47900",
            credits,
            credit_source,
        )
    if region == "QC":
        for line, label in [
            ("130", "Interest"),
            ("199", "Total income"),
            ("275", "Net income"),
            ("299", "Taxable income"),
        ]:
            verify("TP-1", line, label, income, RQ)
        verify("TP-1", "350", "Basic personal amount", bpa, RQ)
        verify("TP-1", "446", "Health services fund contribution", 0, RQ)
        verify("TP-1", "447", "Prescription drug plan premium", 0, RQ)
        verify("TP-1", "450", "Income tax and contributions", regional_tax, RQ)
        verify("TP-1", "478", "Refund", 0, RQ)
    write_json(folder / "facts.json", facts)
    write_json(folder / "slips.json", [slip])
    write_json(folder / "record-issues.json", [])
    write_json(folder / "verified-lines.json", manual)
    return worksheets.run(args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jurisdiction", choices=references(), required=True)
    parser.add_argument("--case", type=Path, required=True)
    args = parser.parse_args()
    print(build_case(args.case, args.jurisdiction))
