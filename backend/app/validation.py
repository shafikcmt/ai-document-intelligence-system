"""Task 3: validation rules. Each returns issues; any 'error' (or low confidence) => manual review."""
from .config import settings

REQUIRED = ["invoice_number", "invoice_date", "supplier_name", "total"]
OPTIONAL = ["customer_name", "currency", "subtotal", "tax"]


def _issue(code, field, severity, msg):
    return {"code": code, "field": field, "severity": severity, "message": msg}


def validate(rec: dict, duplicate_of: int | None = None) -> list[dict]:
    tol, issues = settings.tolerance, []
    for f in REQUIRED:
        if rec.get(f) in (None, ""):
            issues.append(_issue("missing_field", f, "error", f"Required field '{f}' is missing"))
    for f in OPTIONAL:
        if rec.get(f) in (None, ""):
            issues.append(_issue("missing_field", f, "warning", f"Field '{f}' is missing"))
    for f in ("subtotal", "tax", "total"):
        v = rec.get(f)
        if v is not None and v < 0:
            issues.append(_issue("negative_value", f, "error", f"'{f}' is negative ({v})"))
    if rec.get("total") == 0:
        issues.append(_issue("zero_total", "total", "warning", "Total is zero"))
    for f in rec.get("_dropped", []):
        issues.append(_issue("ungrounded_value", f, "warning",
                             f"Extracted '{f}' was not found in the source text and was discarded"))

    items = rec.get("line_items") or []
    line_sum = 0.0
    for i, it in enumerate(items, 1):
        q, u, a = it.get("quantity"), it.get("unit_price"), it.get("amount")
        if q is not None and u is not None and a is not None and abs(q * u - a) > max(tol, 0.005 * abs(a)):
            issues.append(_issue("line_item_mismatch", f"line_items[{i}]", "error",
                                 f"Line {i}: qty {q} x unit {u} = {q * u:.2f} but amount is {a}"))
        if a is not None:
            line_sum += a
        elif q is not None and u is not None:
            line_sum += q * u
    has_amounts = items and all(it.get("amount") is not None or
                                (it.get("quantity") is not None and it.get("unit_price") is not None)
                                for it in items)
    sub, tax, tot = rec.get("subtotal"), rec.get("tax"), rec.get("total")
    if has_amounts and sub is not None and abs(line_sum - sub) > tol:
        issues.append(_issue("subtotal_mismatch", "subtotal", "error",
                             f"Line items sum to {line_sum:.2f} but subtotal is {sub:.2f}"))
    if sub is not None and tax is not None and tot is not None and abs(sub + tax - tot) > tol:
        issues.append(_issue("total_mismatch", "total", "error",
                             f"subtotal {sub:.2f} + tax {tax:.2f} = {sub + tax:.2f} but total is {tot:.2f}"))
    elif sub is None and has_amounts and tax is not None and tot is not None and abs(line_sum + tax - tot) > tol:
        issues.append(_issue("total_mismatch", "total", "error",
                             f"line items {line_sum:.2f} + tax {tax:.2f} != total {tot:.2f}"))
    if sub is not None and tot is not None and tax is None and tot < sub - tol:
        issues.append(_issue("total_below_subtotal", "total", "error", "Total is lower than subtotal"))
    if duplicate_of:
        issues.append(_issue("duplicate_invoice", "invoice_number", "error",
                             f"Same invoice number + supplier already exists (invoice id {duplicate_of})"))
    if (rec.get("confidence") or 0) < 0.5:
        issues.append(_issue("low_confidence", None, "warning",
                             f"Extraction confidence {rec.get('confidence')} below 0.5"))
    return issues


def needs_review(issues: list[dict]) -> bool:
    return any(i["severity"] == "error" for i in issues) or any(i["code"] == "low_confidence" for i in issues)
