"""Coordinate full-history replay. Produce year-specific reviewed/provisional workpapers."""
from collections import defaultdict
from decimal import Decimal, localcontext, ROUND_HALF_UP

from . import capital, fx, superficial_losses, trading_activity, transfers
from .readers.generic_csv import number
from .storage import write_json


def cash(x):
    return str(x.quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def balances(legs, year):
    result = defaultdict(
        lambda: {k: Decimal(0) for k in ("opening", "additions", "reductions", "ending")}
    )

    def movement(r, asset, delta):
        # Consideration and fee data are insufficient to infer a complete CAD cash ledger.
        if asset == "CAD":
            return
        rec = result[(r["account"], asset)]
        if r["day"][:4] < year:
            rec["opening"] += delta
        elif r["kind"] == "opening":
            rec["opening"] += delta
        elif delta > 0:
            rec["additions"] += delta
        else:
            rec["reductions"] -= delta
        rec["ending"] += delta

    for r in legs:
        if r["day"][:4] > year:
            continue
        kind = r["kind"]
        if kind in {"buy", "sell", "opening", "reward", "transfer-in", "transfer-out"}:
            qty = number(r["units"])
            movement(r, r["asset"], -qty if kind in {"sell", "transfer-out"} else qty)
        if number(r["fee"]):
            movement(r, r["fee_currency"], -number(r["fee"]))
    return [
        dict(account=acc, asset=asset, **{k: str(v) for k, v in values.items()})
        for (acc, asset), values in sorted(result.items())
    ]


def cross_checks(legs):
    issues = []
    observed = defaultdict(list)
    treatments = defaultdict(set)
    chronology = defaultdict(list)
    for r in legs:
        if r["kind"] in {"buy", "sell", "reward", "opening"}:
            key = (r["account"], r["asset"], r["kind"], r["day"], number(r["units"]))
            observed[key].append(r)
            if r["account_type"] == "taxable":
                treatments[r["asset"]].add(r["treatment"])
                chronology[(r["time"], r["asset"])].append(r)
    for group in observed.values():
        if len({r.get("reader") for r in group}) > 1:
            issues.append(
                {
                    "ref": group[0]["id"],
                    "issue": "Possible duplicate across representations; reconcile original broker references",
                }
            )
    for asset, classifications in treatments.items():
        if {"business", "capital"} <= classifications:
            issues.append(
                {
                    "ref": asset,
                    "issue": "Verify investment/trading inventory segregation and any conversion of use",
                }
            )
        if asset in {"USD", "EUR", "GBP", "JPY", "CHF", "AUD"}:
            issues.append(
                {
                    "ref": asset,
                    "issue": "Review special Canadian foreign-currency gain/loss rules before using this pool",
                }
            )
    for group in chronology.values():
        if {"sell", "buy"} <= {r["kind"] for r in group}:
            issues.append(
                {
                    "ref": group[0]["id"],
                    "issue": "Acquisition and sale of identical property have the same timestamp; verify fill ordering before accepting costs",
                }
            )
    return issues


def build(root, raw, controls, quotes, year):
    if not 1900 <= int(year) <= 9999:
        raise ValueError("Invalid year")
    year = str(year)
    with localcontext() as ctx:
        ctx.prec = 50
        legs = fx.convert(raw, quotes)
        through = [r for r in legs if r["day"][:4] <= year]
        during = [r for r in through if r["day"].startswith(year + "-")]
        tr = transfers.match(legs, set(controls.get("owned_accounts", [])))
        cap = capital.calculate(through, tr["confirmed_ids"])
        target_sales = [r for r in cap["dispositions"] if r["day"].startswith(year + "-")]
        # A prior disallowed loss can change a later pool even if its sale was in a prior tax year.
        screening = superficial_losses.screen(legs, cap["dispositions"], controls)
        activity = trading_activity.summarize(during)
        refs = {r["id"] for r in through}
        issues = (
            [i for i in tr["exceptions"] if i["ref"] in refs]
            + cap["exceptions"]
            + screening["exceptions"]
            + activity["exceptions"]
        )
        issues.extend(cross_checks(through))
        for r in through:
            if r["account_type"] != "registered":
                issues.extend({"ref": r["id"], "issue": i} for i in r["valuation_issues"])
        if not raw and year not in controls.get("confirmed_no_activity_years", []):
            issues.append(
                {"ref": year, "issue": "No records imported; confirm investment activity"}
            )
        if raw and not during and year not in controls.get("confirmed_no_activity_years", []):
            issues.append({"ref": year, "issue": "No records for tax year; verify completeness"})
        if during:
            if year in controls.get("confirmed_no_activity_years", []):
                issues.append(
                    {
                        "ref": year,
                        "issue": "No-activity statement conflicts with imported transactions",
                    }
                )
            if not controls.get("opening_positions_verified") or not controls.get(
                "trade_history_verified"
            ):
                issues.append(
                    {
                        "ref": year,
                        "issue": "Confirm opening positions, year-end holdings and transaction history against independent statements",
                    }
                )
            if (
                not controls.get("coverage_start")
                or controls["coverage_start"] > year + "-01-01"
                or not controls.get("coverage_end")
                or controls["coverage_end"] < year + "-12-31"
            ):
                issues.append(
                    {"ref": year, "issue": "Document full-year coverage for all accounts"}
                )
        unique = {(i["ref"], i["issue"]): i for i in issues}
        total = sum((number(s["gain_before_adjustments"]) for s in target_sales), Decimal(0))
        summary = {
            "year": int(year),
            "dispositions": target_sales,
            "balances": balances(legs, year),
            "pool_balances": cap["balances"],
            "gross_gain_before_review": str(total),
            "rounding": {
                "rounded_aggregate": cash(total),
                "sum_individually_rounded": str(
                    sum(
                        (Decimal(cash(number(s["gain_before_adjustments"]))) for s in target_sales),
                        Decimal(0),
                    )
                ),
            },
            "return_inputs": []
            if unique or not target_sales
            else [
                {
                    "category": "Schedule 3 capital dispositions",
                    "gain_cad": cash(total),
                    "detail": "Classify by Schedule 3 property type; see each disposition",
                }
            ],
            "exceptions": list(unique.values()),
            "status": "needs-review" if unique else "reconciled",
        }
        base = root / "investments"
        for name, obj in (
            ("valuations", legs),
            ("transfers", tr),
            (f"capital-{year}", cap),
            (f"superficial-{year}", screening),
            (f"trading-{year}", activity),
            (f"summary-{year}", summary),
        ):
            write_json(base / (name + ".json"), obj)
        year_dir = root / "years" / year
        year_dir.mkdir(parents=True, exist_ok=True)
        write_json(year_dir / "investment-issues.json", summary["exceptions"])
        return summary
