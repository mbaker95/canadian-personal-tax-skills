"""Collect proposed fields from PDF pages. Acceptance requires a source review."""
import re

from .inventory import folder_for, indexed_rows, invalidate, snapshot
from .storage import read_json, write_json


SLIP_PATTERN = re.compile(r"\b(T5008|T5007|T5003|T5013|T4A\(P\)|T4A\(OAS\)|T4RSP|T4RIF|T4FHSA|T4A|T4E|T4PS|T4|T5|T3|RL[- ]?\d{1,2})\b", re.I)
BOX_PATTERN = re.compile(r"^\s*(?:box|case)\s*[-:# ]*([A-Z]?\d{1,3}[A-Z]?|[A-Z])\b[^\n]*?[:=]\s*\$?\s*(-?[0-9][0-9,]*(?:\.\d{1,4})?)\s*$", re.I | re.M)


def explicit_values(text):
    """Read explicit labels; printed CRA box grids require visual interpretation."""
    suggested = {}
    slip_type = SLIP_PATTERN.search(text)
    if slip_type:
        suggested["type"] = slip_type.group(1).upper()
    patterns = {
        "year": r"(?:tax\s*year|taxation\s*year|ann[ée]e)\s*[:=]\s*(\d{4})",
        "issuer": r"(?:issuer|employer|employeur|[ée]metteur)\s*[:=]\s*([^\n]{1,140})",
        "document_status": r"(?:document status|slip status|statut)\s*[:=]\s*(original|amended|cancelled|modifi[ée]|annul[ée])",
    }
    for name, pattern in patterns.items():
        match = re.search(pattern, text, re.I)
        if match:
            suggested[name] = match.group(1).strip()
    boxes = {}
    conflicting = set()
    for box, value in BOX_PATTERN.findall(text):
        box = box.upper()
        if re.fullmatch(r"\d{9}", value) or (suggested.get("type") == "T4" and box in {"12", "54"}):
            continue
        if "," in value:
            if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d{1,4})?", value):
                value = value.replace(",", "")
            elif re.fullmatch(r"-?\d+,\d{2}", value):
                value = value.replace(",", ".")
            else:
                continue
        if box in boxes and boxes[box] != value:
            conflicting.add(box)
        boxes[box] = value
    suggested["boxes"] = {k: v for k, v in boxes.items() if k not in conflicting}
    return suggested


def widget_labels(page):
    """Return only explicitly identified tax fields; omit government IDs and names."""
    lines = []
    for reference in page.get("/Annots", []):
        widget = reference.get_object()
        if widget.get("/Subtype") != "/Widget":
            continue
        parent = widget.get("/Parent")
        parent = parent.get_object() if parent else {}
        label = str(widget.get("/T") or parent.get("/T") or "").strip()
        value = widget.get("/V", parent.get("/V"))
        allowed = re.fullmatch(r"(?:box|case)[ _-]*([0-9]{1,3}|[A-Za-z])", label, re.I)
        if allowed and value is not None:
            lines.append(f"Box {allowed.group(1)}: {value}")
        elif label.lower() in {"tax year", "issuer", "employer", "document status", "slip type"}:
            lines.append(f"{label}: {value or ''}")
    return "\n".join(lines)


def pages(folder, row):
    base = {"evidence_id": row["id"], "path": row["path"]}
    if row["format"] != "pdf":
        return [{**base, "locator": "file", "mode": "identify-document", "suggested": {}}]
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        with (folder / row["path"]).open("rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted and not reader.decrypt(""):
                return [{**base, "locator": "file", "mode": "locked-pdf", "suggested": {}}]
            result = []
            for n, page in enumerate(reader.pages, 1):
                try:
                    content = (page.extract_text() or "") + "\n" + widget_labels(page)
                    mode = "verify-page" if content.strip() else "visual-review"
                    suggestion = explicit_values(content)
                except (PyPdfError, ValueError, KeyError, TypeError):
                    mode, suggestion = "visual-review", {}
                result.append({**base, "locator": f"page:{n}", "mode": mode, "suggested": suggestion})
            return result or [{**base, "locator": "file", "mode": "empty-pdf", "suggested": {}}]
    except (PyPdfError, ValueError, KeyError, TypeError, OSError):
        return [{**base, "locator": "file", "mode": "unreadable-pdf", "suggested": {}}]


def extract(args):
    folder = folder_for(args)
    rows = indexed_rows(folder)
    proposals = [p for row in rows for p in pages(folder, row)]
    result = {"schema_version": 1, "year": args.year, "inputs": snapshot(rows),
              "candidates": proposals}
    path = folder / "slip-proposals.json"
    if read_json(path) != result:
        invalidate(folder, "Review proposed slip fields against their source pages.")
        write_json(path, result)
    return {"source_documents": len(rows), "locations_for_review": len(proposals)}
