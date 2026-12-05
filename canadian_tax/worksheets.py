"""Reproducible, explicitly bounded Canadian T1 and TP-1 workpapers."""
from collections import defaultdict
from decimal import Decimal

from . import benefits, carryforwards, resources
from .benefits import cents, number
from .storage import case_root, file_digest, read_json, write_json, year_dir

ZERO = Decimal(0)
# Published base amounts and thresholds on the 2024 and 2025 return / BC428 / S6 / S8.
BC_RULES = {
    2024: {
        "bpa": 15705,
        "cea": 1433,
        "bc_bpa": 12580,
        "bc_reduction": 547,
        "bc_start": 24338,
        "cwb": 1590,
        "cwb_start": 26149,
        "ei_percent": "1.66",
        "mie": 63200,
        "ympe": 68500,
    },
    2025: {
        "bpa": 16129,
        "cea": 1471,
        "bc_bpa": 12932,
        "bc_reduction": 562,
        "bc_start": 25020,
        "cwb": 1633,
        "cwb_start": 26855,
        "ei_percent": "1.64",
        "mie": 65700,
        "ympe": 71300,
    },
}
# Source amounts already included in another slip box are deliberately excluded here.
SLIP_MAP = {
    "T4": {
        "14": ("10100", "Employment income"),
        "22": ("43700", "Income tax deducted"),
        "44": ("21200", "Union dues"),
        "20": ("20700", "Registered pension plan contributions"),
    },
    "T5": {"13": ("12100", "Interest and other investment income")},
    "T4A(OAS)": {
        "18": ("11300", "Old age security pension"),
        "22": ("43700", "Income tax deducted"),
    },
    "T4A(P)": {
        "20": ("11400", "CPP or QPP benefits"),
        "22": ("43700", "Income tax deducted"),
    },
    "T4E": {
        "14": ("11900", "Employment insurance benefits"),
        "22": ("43700", "Income tax deducted"),
    },
}
INCOME_LINES = {
    "10100",
    "11300",
    "11400",
    "11500",
    "11900",
    "12000",
    "12100",
    "12500",
    "12600",
    "12700",
    "12900",
    "13000",
    "13010",
    "13500",
    "13700",
    "13900",
    "14100",
    "14300",
}
NET_DEDUCTIONS = {
    "20700",
    "20800",
    "20805",
    "21000",
    "21200",
    "21300",
    "21400",
    "21500",
    "21900",
    "22000",
    "22100",
    "22215",
    "22400",
    "22900",
    "23100",
    "23200",
    "23500",
}
TAXABLE_DEDUCTIONS = {
    "24400",
    "24900",
    "25000",
    "25100",
    "25200",
    "25300",
    "25400",
    "25500",
    "25600",
}
T4_INFO = {
    "10",
    "12",
    "16",
    "16A",
    "17",
    "17A",
    "18",
    "24",
    "26",
    "28",
    "29",
    "40",
    "45",
    "50",
    "52",
    "54",
}
BENEFIT_SOURCES = {"T4A(P)": {"14", "15", "16", "17", "18", "19", "21", "23"}}
# Aggregated independently calculated amounts used for cases outside the narrowly tested profile.
MANUAL_TOTALS = {"43500", "48200"}


def quant(value):
    return Decimal(cents(value))


def progressive_tax(income, table):
    """Round at each bracket boundary, as the annual paper-form base amounts do."""
    if income <= 0:
        return ZERO
    previous, tax = ZERO, ZERO
    for top, percent in table:
        upper = Decimal(top) if top is not None else income
        chunk = min(income, upper) - previous
        tax = quant(tax + chunk * Decimal(percent) / 100)
        if income <= upper:
            return tax
        previous = upper
    raise ValueError("Tax table missing its final band.")


def current_inputs(folder):
    root = folder.parent.parent
    year = int(folder.name)
    paths = [
        folder / name
        for name in (
            "facts.json",
            "slips.json",
            "record-issues.json",
            "investment-issues.json",
            "evidence.csv",
            "verified-lines.json",
            "fact-evidence.json",
        )
    ]
    paths += [
        root / "investments" / f"summary-{year}.json",
        root / "investments" / "controls.json",
    ]
    result = {
        p.relative_to(root).as_posix(): file_digest(p) for p in paths if p.is_file()
    }
    result["rule-brackets"] = carryforwards.digest(
        resources.data("brackets.json")[str(year)]
    )
    result["rule-engine"] = file_digest(__file__)
    # Hash only relevant loss data from earlier years; later-year bookkeeping is independent.
    for prior in read_json(root / "case.json")["years"]:
        if prior < year:
            item = read_json(root / "years" / str(prior) / "facts.json", {}).get(
                "net_capital_loss"
            )
            result[f"prior-loss-{prior}"] = carryforwards.digest(item)
    return result


def build(folder):
    year = int(folder.name)
    root = folder.parent.parent
    facts = read_json(folder / "facts.json", {})
    province = str(facts.get("jurisdiction", "")).upper()
    if province not in resources.JURISDICTIONS:
        raise ValueError("Confirm the jurisdiction for this tax year before building.")
    if year not in resources.YEARS:
        raise ValueError("Annual rules are available for 2022 through 2026.")
    sources = resources.select(year, province)
    pkg = sources[0]["url"]
    rate_url = next(r["url"] for r in sources if r["id"] == "tax-brackets")
    issues, lines = [], {}
    amounts = defaultdict(Decimal)
    evidence = defaultdict(set)
    labels = {}
    fact_ids = facts.get("evidence_ids") or []

    def issue(message):
        if message not in issues:
            issues.append(message)

    def add(line, label, value, refs, source=pkg, form="T1", status="calculated"):
        if year == 2026 and status == "calculated":
            status = "estimated"
        lines[form, line] = {
            "form": form,
            "line": line,
            "label": label,
            "amount": cents(value),
            "evidence_ids": sorted(set(refs)),
            "source": source,
            "status": status,
        }

    def record(line, label, value, refs):
        amounts[line] += value
        labels[line] = label
        evidence[line].update(refs)

    if year == 2026:
        issue(
            "2026 uses published rates for planning. Verify final forms and product certification before filing."
        )
    if facts.get("residence_status") != "full-year":
        issue(
            "Verify full-year residence or use the applicable newcomer, emigrant or nonresident forms."
        )
    for flag in ("income_complete", "deductions_complete"):
        if facts.get(flag) is not True:
            issue(f"Confirm {flag} for this year.")
    if not fact_ids:
        issue("Document the intake evidence supporting residence and completeness.")
    open_slips = read_json(folder / "record-issues.json", [])
    if any(
        not isinstance(i, dict)
        or i.get("status") not in ("resolved", "verified", "answered")
        for i in open_slips
    ):
        issue("Resolve the slip inventory exceptions.")
    slips = read_json(folder / "slips.json", None)
    if slips is None:
        issue(
            "Reconcile the year's slips, including an explicitly reviewed empty inventory."
        )
        slips = []
    t4s = []
    for slip in slips:
        kind = slip["type"].upper()
        boxes = slip.get("boxes", {})
        refs = slip.get("evidence_ids", [])
        if (
            slip.get("year") != year
            or slip.get("status") != "verified"
            or slip.get("currency") != "CAD"
            or not refs
        ):
            issue(f"Confirm year, currency and source for {slip.get('id','slip')}.")
            continue
        if kind == "T4":
            t4s.append(slip)
        mapping = SLIP_MAP.get(kind, {})
        extra = (
            set(boxes)
            - set(mapping)
            - (T4_INFO if kind == "T4" else BENEFIT_SOURCES.get(kind, set()))
        )
        if not mapping or extra:
            issue(
                f"Reconcile {kind} {slip['id']} and supplementary boxes {', '.join(sorted(extra))} with the official guide."
            )
        for box, (line, label) in mapping.items():
            if box in boxes:
                record(line, label, number(boxes[box]), refs)
    # Validated manual entries supply a tax-form calculation, never a guessed tax result.
    manual = read_json(folder / "verified-lines.json", [])
    for row in manual:
        form, line = row["form"], str(row["line"])
        if (
            not row.get("evidence_ids")
            or not row.get("source")
            or row.get("status") != "verified"
        ):
            issue(f"Verify the source and evidence for {form} {line}.")
            continue
        if (form, line) in lines or (form == "T1" and line in amounts):
            issue(f"Duplicate line {form} {line}; reconcile once.")
            continue
        amount = number(row["amount"])
        if form == "T1":
            allowed = (
                INCOME_LINES
                | NET_DEDUCTIONS
                | TAXABLE_DEDUCTIONS
                | MANUAL_TOTALS
                | {"43700"}
            ) - {"25300"}
            if line not in allowed:
                issue(
                    f"Unsupported manual T1 line {line}; verify with the year's forms."
                )
                continue
            record(line, row["label"], amount, row["evidence_ids"])
        add(
            line,
            row["label"],
            amount,
            row["evidence_ids"],
            row["source"],
            form,
            "verified",
        )

    investments = read_json(root / "investments" / f"summary-{year}.json", {})
    if investments.get("exceptions"):
        issue(
            "Resolve investment classification, acquisitions and valuation exceptions."
        )
    if investments.get("return_inputs"):
        schedule = facts.get("reviewed_schedule_3") or {}
        if (
            not schedule.get("evidence_ids")
            or "taxable_gain" not in schedule
            or number(schedule["taxable_gain"]) != amounts.get("12700", ZERO)
            or number(schedule.get("source_gain", 0))
            != number(investments["gross_gain_before_review"])
        ):
            issue(
                "Match the reconciled dispositions to a reviewed Schedule 3, line 12700 and any net capital loss."
            )
    loss_rows = carryforwards.calculate(root, year)
    loss = next((r for r in loss_rows if r["year"] == year), None)
    if loss:
        claim = number(loss["used_line_25300"])
        if claim > amounts.get("12700", ZERO):
            issue(
                "Prior net capital loss claim exceeds line 12700; reconcile Schedule 3."
            )
        else:
            record(
                "25300",
                "Net capital losses of other years",
                claim,
                loss["evidence_ids"],
            )

    all_ids = set(fact_ids)
    for refs in evidence.values():
        all_ids.update(refs)
    rules = BC_RULES.get(year, {})
    payroll_ok = not t4s
    base_cpp = ei = ZERO
    if (
        len(t4s) == 1
        and facts.get("standard_cpp") is True
        and rules
        and province != "QC"
    ):
        boxes = t4s[0]["boxes"]
        # Only the verified normal, non-prorated one-employer range. Overpayments and CPP2 require S8.
        if {"14", "16", "18", "24", "26"} <= boxes.keys() and not (
            {"17", "17A", "16A"} & boxes.keys()
        ):
            wages, actual_cpp, actual_ei, insurable, pensionable = (
                number(boxes[k]) for k in ("14", "16", "18", "24", "26")
            )
            contrib = max(ZERO, pensionable - 3500)
            base_cpp = quant(contrib * Decimal(".0495"))
            enhanced = quant(contrib * Decimal(".01"))
            ei = quant(insurable * number(rules["ei_percent"]) / 100)
            payroll_ok = (
                3500 < wages <= min(rules["mie"], rules["ympe"])
                and wages == pensionable == insurable
                and actual_cpp == base_cpp + enhanced
                and ei == actual_ei
                and "22215" not in amounts
            )
            if payroll_ok:
                record(
                    "22215", "Enhanced CPP deduction", enhanced, t4s[0]["evidence_ids"]
                )
                add("30800", "Base CPP contributions", base_cpp, t4s[0]["evidence_ids"])
                add(
                    "31200", "Employment insurance premiums", ei, t4s[0]["evidence_ids"]
                )
    if not payroll_ok and "22215" not in amounts:
        issue(
            "Complete Schedule 8 / RC381 and the EI worksheet. Verify any CPP/QPP or EI overpayment and deduction."
        )
    for line, value in amounts.items():
        if ("T1", line) not in lines:
            add(line, labels[line], value, evidence[line])
    income = sum((amounts[k] for k in INCOME_LINES), ZERO)
    deductions = sum((amounts[k] for k in NET_DEDUCTIONS), ZERO)
    net = max(ZERO, income - deductions)
    taxable = max(ZERO, net - sum((amounts[k] for k in TAXABLE_DEDUCTIONS), ZERO))
    add("15000", "Total income", income, all_ids)
    add("23600", "Net income", net, all_ids)
    add("26000", "Taxable income", taxable, all_ids)
    tables = resources.data("brackets.json")[str(year)]
    fed_gross = progressive_tax(taxable, tables["CA"])
    add("40400", "Federal tax on taxable income", fed_gross, all_ids, rate_url)
    profile = facts.get("profile")
    # Bank interest on a minor's own earnings. The narrow range is below every
    # 2025 basic personal amount. Registry, housing and family credits are checked separately.
    youth = (
        year == 2025
        and profile == "youth-bank-interest"
        and not issues
        and not manual
        and 13 <= facts.get("age_at_year_end", 0) <= 16
        and facts.get("marital_status") == "single"
        and facts.get("dependants") == 0
        and facts.get("own_earned_savings") is True
        and facts.get("other_credits_and_contributions_checked") is True
        and facts.get("lives_with_parent_without_rent") is True
        and slips
        and all(
            slip["type"].upper() == "T5" and set(slip["boxes"]) == {"13"}
            for slip in slips
        )
        and ZERO < taxable == net == income == amounts["12100"] <= 1000
        and not loss
        and not investments.get("return_inputs")
    )
    if province == "QC":
        rq = next(s["url"] for s in sources if s["id"] == "TP1-package")
        if youth and facts.get("quebec_interest_and_exemptions_checked") is True:
            for code, label in (
                ("130", "Interest and other investment income"),
                ("199", "Total income"),
                ("275", "Net income"),
                ("299", "Taxable income"),
            ):
                add(code, label, taxable, all_ids, rq, "TP-1")
            add("350", "Basic personal amount", Decimal(18571), all_ids, rq, "TP-1")
            add("450", "Income tax and contributions", ZERO, all_ids, rq, "TP-1")
            add("478", "Refund", ZERO, all_ids, rq, "TP-1")
        if ("TP-1", "299") in lines:
            gross = progressive_tax(
                number(lines["TP-1", "299"]["amount"]), tables["QC"]
            )
            add(
                "401",
                "Quebec income tax on taxable income",
                gross,
                lines["TP-1", "299"]["evidence_ids"],
                rq,
                "TP-1",
            )
        if (
            ("TP-1", "299") not in lines
            or not any(("TP-1", line) in lines for line in ("478", "479"))
            or not (
                facts.get("quebec_return_and_abatement_checked") is True
                or (
                    youth
                    and facts.get("quebec_interest_and_exemptions_checked") is True
                )
            )
        ):
            issue(
                "Verify Quebec TP-1 line 299 and final refund or balance on lines 478/479, credits, contributions and federal Quebec abatement."
            )
    else:
        provincial_gross = progressive_tax(taxable, tables[province])
        add(
            "gross-tax",
            "Tax on taxable income before credits",
            provincial_gross,
            all_ids,
            rate_url,
            province + "428",
        )
    if province in ("YT", "NT", "NU") and not facts.get("northern_deduction_checked"):
        issue(
            "Check zone, continuous residence and eligibility for T2222; territorial residence alone does not establish a claim."
        )

    settled = False
    profile = facts.get("profile")
    normal_items = {
        k
        for k, v in amounts.items()
        if v and k not in {"10100", "12100", "22215", "43700"}
    }
    if youth and not issues:
        add("30000", "Federal basic personal amount", Decimal(16129), all_ids)
        add("35000", "Federal non-refundable tax credits", Decimal("2338.71"), all_ids)
        add("42000", "Net federal tax", ZERO, all_ids)
        if province != "QC":
            add("42800", "Provincial or territorial tax", ZERO, all_ids)
        territorial_credit = ZERO
        if province in ("NT", "NU"):
            rate = Decimal(".026") if province == "NT" else Decimal(".02")
            territorial_credit = quant(net * rate)
            add(
                "47900",
                "Territorial cost of living credit",
                territorial_credit,
                all_ids,
            )
        add("43500", "Total payable", ZERO, all_ids)
        add("48200", "Total credits", territorial_credit, all_ids)
        settled = True
    elif (
        province == "BC"
        and rules
        and profile == "bc-single-basic"
        and payroll_ok
        and not manual
        and not normal_items
        and not issues
        and 19 <= facts.get("age_at_year_end", 0) < 65
        and net < 60000
        and facts.get("other_credits_and_contributions_checked") is True
        and isinstance(facts.get("basic_cwb_eligible"), bool)
        and facts.get("marital_status") == "single"
        and facts.get("dependants") == 0
        and number(facts.get("advanced_cwb", -1)) == 0
        and number(facts.get("other_taxable_income", -1)) == 0
    ):
        cea = min(number(rules["cea"]), amounts["10100"])
        add("30000", "Federal basic personal amount", number(rules["bpa"]), fact_ids)
        add("31260", "Canada employment amount", cea, all_ids)
        fed_rate = number(tables["CA"][0][1]) / 100
        fed_credit = quant((number(rules["bpa"]) + cea + base_cpp + ei) * fed_rate)
        add("35000", "Federal non-refundable tax credits", fed_credit, all_ids)
        federal = max(ZERO, fed_gross - fed_credit)
        add("42000", "Net federal tax", federal, all_ids)
        bc_credit = quant((number(rules["bc_bpa"]) + base_cpp + ei) * Decimal(".0506"))
        reduction = max(
            ZERO,
            number(rules["bc_reduction"])
            - quant(max(ZERO, net - rules["bc_start"]) * Decimal(".0356")),
        )
        bc_payable = max(ZERO, provincial_gross - bc_credit - reduction)
        add("42800", "British Columbia tax", bc_payable, all_ids)
        credit = ZERO
        if facts["basic_cwb_eligible"]:
            initial = min(
                number(rules["cwb"]),
                quant(max(ZERO, amounts["10100"] - 3000) * Decimal(".27")),
            )
            credit = max(
                ZERO,
                initial - quant(max(ZERO, net - rules["cwb_start"]) * Decimal(".15")),
            )
        add("45300", "Basic Canada workers benefit", credit, all_ids)
        add("43500", "Total payable", federal + bc_payable, all_ids)
        # In this single-person wage/interest profile, BC479 adjusted income equals net income.
        sales_credit = max(ZERO, 75 - quant(max(ZERO, net - 15000) * Decimal(".02")))
        eligible = facts.get("bc_sales_tax_credit_eligible")
        if sales_credit and not isinstance(eligible, bool):
            issue("Confirm BC479 sales tax credit eligibility before calculating a refund.")
        else:
            if eligible and sales_credit:
                source = f"https://www.canada.ca/content/dam/cra-arc/formspubs/pbg/5010-tc/5010-tc-{year % 100:02d}e.pdf"
                add("47900", "BC sales tax credit", sales_credit, all_ids, source)
            else:
                sales_credit = ZERO
            add("48200", "Total credits", amounts["43700"] + credit + sales_credit, all_ids)
            settled = True
    elif not issues and ("T1", "43500") in lines and ("T1", "48200") in lines:
        settled = True
    if settled:
        delta = number(lines["T1", "48200"]["amount"]) - number(
            lines["T1", "43500"]["amount"]
        )
        add(
            "48400" if delta >= 0 else "48500",
            "Refund" if delta >= 0 else "Balance owing",
            abs(delta),
            all_ids,
        )
    else:
        issue(
            "Complete remaining federal and jurisdiction credit schedules and verify lines 43500 and 48200 before quoting a refund."
        )
    if issues:
        for key in (
            ("T1", "15000"),
            ("T1", "23600"),
            ("T1", "26000"),
            ("T1", "40400"),
            (province + "428", "gross-tax"),
        ):
            if key in lines:
                lines[key]["status"] = "estimated"
    return list(lines.values()), [{"kind": "return", "detail": i} for i in issues], loss


def run(args):
    folder = year_dir(case_root(args.case), args.year)
    lines, issues, loss = build(folder)
    write_json(folder / "lines.json", lines)
    write_json(folder / "return-issues.json", issues)
    write_json(
        folder / "worksheet-state.json", {"loss_digest": carryforwards.digest(loss)}
    )
    write_json(folder / "worksheet-inputs.json", current_inputs(folder))
    return {"year": args.year, "lines": len(lines), "issues": issues}


def register(subparsers):
    commands = subparsers.add_parser("return").add_subparsers(required=True)
    for name, func in (
        ("build", run),
        ("roll-forward", carryforwards.run),
        ("estimate-benefits", benefits.run),
    ):
        parser = commands.add_parser(name)
        parser.add_argument("--case", required=True)
        parser.add_argument("--year", type=int, choices=resources.YEARS, required=True)
        parser.set_defaults(run=func)
