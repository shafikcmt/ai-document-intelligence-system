"""Structured extraction from tables: map columns by alias, group rows per invoice."""
import re
from collections import OrderedDict
from .common import clean_record, to_number
from .heuristic import extract_text

ALIASES = {
    "invoice_number": ["invoice number", "invoice no", "invoice #", "invoice id", "invoice", "inv no", "inv #", "bill no"],
    "invoice_date": ["invoice date", "date", "issue date", "billing date"],
    "supplier_name": ["supplier", "supplier name", "vendor", "vendor name", "seller", "from"],
    "customer_name": ["customer", "customer name", "client", "bill to", "buyer", "sold to"],
    "subtotal": ["subtotal", "sub total", "net amount", "net total"],
    "tax": ["tax", "vat", "gst", "tax amount"],
    "total": ["total", "grand total", "invoice total", "total amount", "amount due"],
    "currency": ["currency", "curr", "ccy"],
    "description": ["description", "item", "item description", "product", "particulars"],
    "quantity": ["quantity", "qty", "units"],
    "unit_price": ["unit price", "price", "rate", "unit cost"],
    "amount": ["amount", "line total", "line amount", "ext price"],
}


def _norm(s):
    return re.sub(r"[^a-z0-9# ]", " ", str(s).lower()).strip()


def _map_columns(cols):
    mapping, used = {}, set()
    normed = [_norm(c) for c in cols]
    for field, aliases in ALIASES.items():  # exact alias match first (priority by alias order)
        for a in aliases:
            for i, n in enumerate(normed):
                if n == a and i not in used:
                    mapping[field] = i
                    used.add(i)
                    break
            if field in mapping:
                break
    return mapping


def extract_table(table: dict) -> list[dict]:
    cols, rows = table["columns"], table["rows"]
    m = _map_columns(cols)
    if "total" not in m and "amount" not in m and "invoice_number" not in m:
        return []  # unrecognised layout; caller falls back to text strategies
    val = lambda r, f: (r[m[f]] if f in m and m[f] < len(r) else None)
    groups = OrderedDict()
    for r in rows:
        key = val(r, "invoice_number")
        key = str(key).strip() if key not in (None, "") else "__single__"
        groups.setdefault(key, []).append(r)
    out = []
    for key, rs in groups.items():
        first = rs[0]
        rec = {f: val(first, f) for f in ("invoice_number", "invoice_date", "supplier_name",
                                          "customer_name", "subtotal", "tax", "total", "currency")}
        has_lines = "description" in m
        if has_lines:
            rec["line_items"] = [{"description": val(r, "description"), "quantity": val(r, "quantity"),
                                  "unit_price": val(r, "unit_price"),
                                  "amount": val(r, "amount") if "amount" in m and m["amount"] != m.get("total") else None}
                                 for r in rs]
        else:
            rec["line_items"] = []
        out.append(clean_record(rec))
    return out
