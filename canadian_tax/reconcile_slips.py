"""Apply page-reviewed decisions, collapse copies and resolve revision chains."""
import hashlib
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from .inventory import folder_for, indexed_rows, invalidate, issue, snapshot
from .storage import read_json, write_json


def check_slip(row, expected_year, evidence_id, locator):
    for key in ("slip_key", "type", "issuer", "currency", "document_status"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"Missing confirmed field {key}.")
    if type(row.get("year")) is not int or row["year"] != expected_year:
        raise ValueError("Confirmed slip year differs from the case year.")
    if not re.fullmatch("[A-Z]{3}", row["currency"]):
        raise ValueError("Use an explicit three-letter slip currency.")
    revision = row.get("revision")
    status = row["document_status"]
    if status not in {"original", "amended", "cancelled"}:
        raise ValueError("Choose original, amended or cancelled.")
    if type(revision) is not int or revision < 0 or (revision == 0) != (status == "original"):
        raise ValueError("Use revision 0 for an original and positive verified revision order for replacements.")
    boxes = row.get("boxes")
    if not isinstance(boxes, dict) or (status != "cancelled" and not boxes):
        raise ValueError("Supply confirmed slip boxes.")
    clean = {}
    for key, value in boxes.items():
        if not re.fullmatch(r"[A-Z]{0,3}\d{0,3}[A-Z]?(?:-\d{1,3})?", key) or not key:
            raise ValueError("Invalid box label.")
        if not isinstance(value, str) or not value.strip() or len(value) > 180:
            raise ValueError("Each confirmed box requires a short string preserving its source value.")
        clean[key] = value.strip()
    detail = row.get("source_detail", "")
    if not isinstance(detail, str) or len(detail) > 200:
        raise ValueError("Use a short source_detail such as a row or cell range.")
    if locator == "file" and not detail.strip():
        raise ValueError("Give the source row, cell range or image location in source_detail.")
    return {**{k: row[k].strip() for k in ("slip_key", "type", "issuer", "currency")},
            "year": expected_year, "document_status": status, "revision": revision, "boxes": clean,
            "evidence_id": evidence_id, "locator": locator, "source_detail": detail.strip()}


def comparable(boxes):
    """Treat equivalent decimal strings as equal while retaining categorical box values."""
    def normalized(value):
        try:
            number = Decimal(value)
        except InvalidOperation:
            return value
        return number if number.is_finite() else value
    return {k: normalized(v) for k, v in boxes.items()}


def resolve_group(group, copies):
    identity = {(s["type"], s["issuer"].casefold(), s["currency"]) for s in copies}
    if len(identity) != 1:
        raise ValueError("Copies assigned the same slip key disagree on issuer, type or currency.")
    versions = defaultdict(list)
    for slip in copies:
        versions[slip["revision"]].append(slip)
    history = []
    for number, version in sorted(versions.items()):
        first = version[0]
        if any(s["document_status"] != first["document_status"] or
               comparable(s["boxes"]) != comparable(first["boxes"]) for s in version[1:]):
            raise ValueError(f"Sources disagree on revision {number}. Review boxes and document status.")
        history.append({"revision": number, "document_status": first["document_status"],
                        "sources": [{k: s[k] for k in ("evidence_id", "locator", "source_detail")}
                                    for s in version]})
    current = versions[max(versions)][0]
    if current["document_status"] == "cancelled":
        return None, history
    tax_year = current["year"]
    stable_id = hashlib.sha256(f"{tax_year}:{group}".encode()).hexdigest()[:16]
    current_sources = history[-1]["sources"]
    return {**{k: current[k] for k in ("year", "type", "issuer", "currency", "boxes", "document_status")},
            "id": "S-" + stable_id, "slip_key": group, "status": "verified",
            "evidence_ids": list(dict.fromkeys(s["evidence_id"] for s in current_sources)),
            "source_locations": current_sources, "revision": current["revision"]}, history


def reconcile(args):
    folder = folder_for(args)
    rows = indexed_rows(folder)
    proposals = read_json(folder / "slip-proposals.json", {})
    if proposals.get("inputs") != snapshot(rows) or proposals.get("year") != args.year:
        invalidate(folder, "Slip proposals are absent or stale.")
        raise ValueError("Run records extract-slips on the current evidence.")
    path = getattr(args, "confirmations", None) or folder / "slip-confirmations.json"
    # Mark any partial run before reading a possibly malformed new confirmation set.
    invalidate(folder, "Slip reconciliation is in progress or needs to be retried.")
    decisions = read_json(path, {"documents": []})
    issues, verified, history, groups = [], [], {}, defaultdict(list)
    if not isinstance(decisions, dict) or not isinstance(decisions.get("documents"), list):
        invalidate(folder, "Invalid confirmations manifest.")
        raise ValueError("Expected a confirmations object with a documents array.")
    # Each decision covers exactly one observed source location. One page may contain several slips.
    observed = {(c["evidence_id"], c["locator"]): c for c in proposals["candidates"]}
    decisions_by_location = defaultdict(list)
    for decision in decisions["documents"]:
        if not isinstance(decision, dict):
            issues.append(issue("invalid-decision", "Expected a source-location object."))
            continue
        key = (decision.get("evidence_id"), decision.get("locator"))
        if not all(isinstance(v, str) for v in key) or key not in observed:
            issues.append(issue("unknown-source", "Confirmation refers to an unknown hash or location."))
            continue
        decisions_by_location[key].append(decision)
    for (evidence_id, locator), candidate in observed.items():
        location = {"evidence_id": evidence_id, "locator": locator}
        matches = decisions_by_location[(evidence_id, locator)]
        if len(matches) != 1:
            detail = "Review this source location." if not matches else "Resolve duplicate decisions for this location."
            issues.append(issue("review-source", detail, **location))
            continue
        decision = matches[0]
        if decision.get("action") == "other":
            reason = decision.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                issues.append(issue("review-source", "Explain how this record is handled elsewhere.", **location))
            continue
        slips = decision.get("slips")
        if decision.get("action") != "confirm" or not isinstance(slips, list) or not slips:
            issues.append(issue("invalid-decision", "Confirm all slip entries or identify the record's other purpose.", **location))
            continue
        if candidate["mode"] in {"locked-pdf", "unreadable-pdf", "empty-pdf"}:
            issues.append(issue("review-source", "Provide a readable copy before confirming fields.", **location))
            continue
        try:
            checked = [check_slip(s, args.year, evidence_id, locator) for s in slips]
        except (ValueError, AttributeError, TypeError) as exc:
            issues.append(issue("invalid-slip", str(exc), **location))
            continue
        for slip in checked:
            groups[slip["slip_key"]].append(slip)
    for group, copies in sorted(groups.items()):
        try:
            slip, revisions = resolve_group(group, copies)
        except ValueError as exc:
            issues.append(issue("conflicting-slips", str(exc), slip_key=group))
            continue
        history[group] = revisions
        if slip is not None:
            verified.append(slip)
    write_json(folder / "slip-history.json", history)
    write_json(folder / "slips.json", verified)
    write_json(folder / "record-issues.json", issues)
    return {"verified_slips": len(verified), "review_items": len(issues)}
