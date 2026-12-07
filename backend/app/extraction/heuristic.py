"""Deterministic fallback extractor (no API key needed). Returns None when unsure."""
import re
from .common import CURRENCY_CODES, CURRENCY_SYMBOLS, to_number, clean_record

NUM = r"([\(\-]?[$€£৳₹¥]?\s?\d[\d.,]*\)?)"


def _find(patterns, text, flags=re.I):
    for p in patterns:
        m = re.search(p, text, flags)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return None


def _amount(label_pats, text):
    for lp in label_pats:
        ms = list(re.finditer(rf"(?im)^\W*{lp}(?![A-Za-z])[^\S\n]*[:\-]?[^\S\n]*(?:[A-Z]{{3}})?[^\S\n]*{NUM}", text))
        if ms:
            return to_number(ms[-1].group(1))
    return None


def parse_line_items(text):
    items = []
    for m in re.finditer(
            rf"(?m)^\s*(?:\d+[.)]?\s+)?([A-Za-z][^\n|\t]{{2,60}}?)\s*[|\t ]\s*(\d+(?:\.\d+)?)\s*[|\t x×]\s*{NUM}\s*[|\t ]\s*{NUM}\s*$", text):
        desc = m.group(1).strip(" |")
        if re.match(r"(?i)(sub\s*total|total|tax|vat|description|item)", desc):
            continue
        items.append({"description": desc, "quantity": m.group(2), "unit_price": m.group(3), "amount": m.group(4)})
    return items


def extract_text(text: str) -> dict:
    inv_no = _find([r"invoice\s*(?:no\.?|number|#|id)\s*[:#\-]?\s*([A-Z0-9][\w\-/]{2,30})",
                    r"\binv(?:oice)?[\s\-#:]+([A-Z0-9][\w\-/]{2,30})"], text)
    if inv_no and inv_no.lower() in ("date", "number", "no"):
        inv_no = None
    date = _find([r"(?:invoice\s*)?date(?:\s*of\s*issue)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})",
                  r"(?:invoice\s*)?date\s*[:\-]?\s*(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})",
                  r"(?:invoice\s*)?date\s*[:\-]?\s*(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
                  r"(?:invoice\s*)?date\s*[:\-]?\s*([A-Za-z]{3,9}\s+\d{1,2},\s*\d{4})"], text)
    supplier = _find([r"(?:supplier|vendor|seller|from)\s*[:\-]\s*([^\n]+)"], text)
    customer = _find([r"(?:bill(?:ed)?\s*to|customer|buyer|client|sold\s*to)\s*[:\-]\s*([^\n]+)"], text)
    if not supplier:  # first non-empty line is often the issuer, accept only if company-like
        first = next((l.strip() for l in text.splitlines() if l.strip() and not l.startswith("---")), "")
        if re.search(r"(?i)\b(ltd|llc|inc|corp|co\.|gmbh|limited|company|enterprises|traders|pvt)\b", first):
            supplier = first
    subtotal = _amount([r"sub\s*-?total", r"net\s*(?:amount|total)"], text)
    tax = _amount([r"(?:tax|vat|gst)(?:\s*\(\s*\d+(?:\.\d+)?\s*%\s*\))?", r"sales\s*tax"], text)
    total = _amount([r"(?:grand\s*)?total(?:\s*(?:due|amount))?", r"amount\s*due", r"balance\s*due"], text)
    currency = _find([r"currency\s*[:\-]?\s*([A-Z]{3})"], text)
    if not currency:
        codes = [c for c in CURRENCY_CODES if re.search(rf"\b{c}\b", text)]
        syms = [v for k, v in CURRENCY_SYMBOLS.items() if k in text]
        pool = set(codes) | set(syms)
        currency = pool.pop() if len(pool) == 1 else None  # ambiguous -> unknown
    return clean_record({"invoice_number": inv_no, "invoice_date": date, "supplier_name": supplier,
                         "customer_name": customer, "subtotal": subtotal, "tax": tax, "total": total,
                         "currency": currency, "line_items": parse_line_items(text)})
