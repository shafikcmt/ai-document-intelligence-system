import re

FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name",
          "subtotal", "tax", "total", "currency", "line_items"]

CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR", "¥": "JPY"}
CURRENCY_CODES = {"USD", "EUR", "GBP", "BDT", "INR", "JPY", "CAD", "AUD", "CHF", "SGD", "AED"}


def to_number(v):
    """Parse '1,234.50', '$12', '(12.00)', '1.234,50' -> float. None if not numeric."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[^\d.,\-]", "", s)
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if re.fullmatch(r"-?\d+,\d{1,2}", s) else s.replace(",", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if neg else n


DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y",
                "%b %d, %Y", "%B %d, %Y", "%Y/%m/%d", "%d.%m.%Y"]


def normalize_date(v):
    import datetime as dt
    if v is None or str(v).strip() == "":
        return None
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    s = re.sub(r"\s+00:00:00$", "", s)
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None  # unparseable -> unknown, never guessed


def clean_record(rec: dict) -> dict:
    out = {k: rec.get(k) for k in FIELDS}
    for k in ("subtotal", "tax", "total"):
        out[k] = to_number(out[k])
    out["invoice_date"] = normalize_date(out["invoice_date"])
    for k in ("invoice_number", "supplier_name", "customer_name"):
        out[k] = (str(out[k]).strip() or None) if out[k] is not None else None
    cur = out["currency"]
    if cur:
        cur = str(cur).strip().upper()
        cur = CURRENCY_SYMBOLS.get(cur, cur)
        out["currency"] = cur if re.fullmatch(r"[A-Z]{3}", cur) else None
    items = []
    for it in out["line_items"] or []:
        if not isinstance(it, dict):
            continue
        items.append({
            "description": (str(it.get("description")).strip() if it.get("description") else None),
            "quantity": to_number(it.get("quantity")),
            "unit_price": to_number(it.get("unit_price")),
            "amount": to_number(it.get("amount")),
        })
    out["line_items"] = items
    return out


def grounded(rec: dict, text: str) -> dict:
    """Anti-hallucination guard: a scalar value must literally appear in the source text.
    Values that don't are set to None and reported."""
    flat = re.sub(r"\s+", " ", text).lower()
    digits = re.sub(r"[^\d]", "", text)
    dropped = []
    for k in ("invoice_number", "supplier_name", "customer_name"):
        v = rec.get(k)
        if v and re.sub(r"\s+", " ", v).lower() not in flat:
            rec[k] = None
            dropped.append(k)
    for k in ("subtotal", "tax", "total"):
        v = rec.get(k)
        if v is not None:
            pat = re.sub(r"[^\d]", "", f"{abs(v):.2f}")
            alt = re.sub(r"[^\d]", "", f"{abs(v):.2f}".rstrip("0").rstrip("."))
            if pat not in digits and alt not in digits:
                rec[k] = None
                dropped.append(k)
    rec["_dropped"] = dropped
    return rec


def confidence(rec: dict) -> float:
    weights = {"invoice_number": .2, "invoice_date": .1, "supplier_name": .15, "customer_name": .05,
               "subtotal": .1, "tax": .05, "total": .25, "currency": .05}
    score = sum(w for k, w in weights.items() if rec.get(k) not in (None, ""))
    score += .05 if rec.get("line_items") else 0
    score -= .1 * len(rec.get("_dropped", []))
    return round(max(0.0, min(1.0, score)), 2)
