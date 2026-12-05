"""Annual federal GST/HST credit and CGEB estimate for a stable eligible household."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .resources import data
from .storage import case_root, read_json, write_json, year_dir

# Base credit, child/additional credit, phase-in threshold, phase-out threshold.
PARAMETERS = {
    2022: (325, 171, 10544, 42335),
    2023: (340, 179, 11039, 44324),
    2024: (349, 184, 11337, 45521),
    2025: (445, 234, 11564, 46432),
}


def number(value):
    if isinstance(value, (bool, float)):
        raise ValueError("Supply a decimal string or integer for a monetary amount.")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Expected a finite decimal amount.") from error
    if not parsed.is_finite():
        raise ValueError("Monetary amount must be finite.")
    return parsed


def cents(value):
    return format(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP), "f")


def estimate(year, household):
    url = (
        f"https://www.canada.ca/content/dam/cra-arc/serv-info/benefits/gstcclc{year%100}-eng.pdf"
        if year in (2022, 2023, 2024)
        else data("references.json")["cgeb"]["en"]
    )
    result = {
        "base_year": year,
        "payment_from": f"{year+1}-07-01",
        "payment_to": f"{year+2}-06-30",
        "program": "GST/HST credit"
        if year <= 2024
        else "Canada Groceries and Essentials Benefit",
        "source": url,
        "annual_entitlement": None,
        "verified_paid": None,
        "estimated_remaining": None,
        "excludes": ["provincial programs", "one-time supplements", "future offsets"],
    }
    if year not in PARAMETERS:
        return dict(
            result,
            status="pending-rules",
            detail="Obtain the published payment-period worksheet.",
        )
    required = {
        "stable_eligible_household",
        "partner",
        "eligible_children",
        "adjusted_family_net_income",
    }
    # The older base-year schedules use family net income before UCCB/RDSP adjustments on line 5.
    if year <= 2023:
        required.add("family_net_income")
    if (
        required - household.keys()
        or household.get("stable_eligible_household") is not True
    ):
        return dict(
            result,
            status="facts-required",
            detail="Confirm eligibility for all quarters, family status, full-custody eligible children and income. Handle changes and shared custody separately.",
        )
    if (
        not isinstance(household["partner"], bool)
        or type(household["eligible_children"]) is not int
        or household["eligible_children"] < 0
    ):
        raise ValueError(
            "Supply a boolean partner and nonnegative integer eligible_children."
        )
    base, child, phase_in, phase_out = map(Decimal, PARAMETERS[year])
    adjusted = number(household["adjusted_family_net_income"])
    supplement_income = (
        number(household["family_net_income"]) if year <= 2023 else adjusted
    )
    children = household["eligible_children"]
    if household["partner"]:
        total = 2 * base + children * child
    elif children:
        total = 2 * base + children * child
    else:
        total = base + min(child, max(0, supplement_income - phase_in) * Decimal(".02"))
    total = max(Decimal(0), total - max(0, adjusted - phase_out) * Decimal(".05"))
    result.update(status="estimate", annual_entitlement=cents(total))
    if household.get("verified_paid") is not None:
        paid = number(household["verified_paid"])
        if paid < 0:
            raise ValueError("Verified payments must be nonnegative.")
        result.update(
            verified_paid=cents(paid), estimated_remaining=cents(total - paid)
        )
    return result


def run(args):
    folder = year_dir(case_root(args.case), args.year)
    result = estimate(
        args.year, read_json(folder / "facts.json", {}).get("benefit_household", {})
    )
    write_json(folder / "benefits.json", result)
    return result
