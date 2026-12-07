import pytest
from app.extraction.common import to_number, normalize_date, grounded, clean_record
from app.extraction.heuristic import extract_text
from app.extraction.spreadsheet import extract_table
from app.extraction.pipeline import extract
from app.processing.readers import ReadResult

TEXT = """Acme Trading Ltd
Invoice No: INV-2024-0042
Date: 2024-03-15
Bill To: Rahim Stores
Currency: USD
Widget | 2 | 10.00 | 20.00
Gadget | 1 | 5.50 | 5.50
Subtotal: 25.50
Tax (10%): 2.55
Total: 28.05
"""


@pytest.mark.parametrize("raw,exp", [("1,234.50", 1234.5), ("$12", 12.0), ("(12.00)", -12.0), ("1.234,50", 1234.5),
                                     ("abc", None), ("", None), (None, None), (7, 7.0)])
def test_to_number(raw, exp):
    assert to_number(raw) == exp


@pytest.mark.parametrize("raw,exp", [("2024-03-15", "2024-03-15"), ("15/03/2024", "2024-03-15"),
                                     ("March 15, 2024", "2024-03-15"), ("garbage", None), (None, None)])
def test_dates(raw, exp):
    assert normalize_date(raw) == exp


def test_heuristic_extracts_all_fields():
    r = extract_text(TEXT)
    assert (r["invoice_number"], r["invoice_date"], r["customer_name"], r["currency"]) == \
           ("INV-2024-0042", "2024-03-15", "Rahim Stores", "USD")
    assert (r["subtotal"], r["tax"], r["total"]) == (25.5, 2.55, 28.05)
    assert r["supplier_name"] == "Acme Trading Ltd" and len(r["line_items"]) == 2


def test_missing_values_are_null_not_invented():
    r = extract_text("Some Shop\nThanks for shopping\nTotal: 42.50")
    assert r["invoice_number"] is None and r["invoice_date"] is None and r["supplier_name"] is None
    assert r["subtotal"] is None and r["tax"] is None and r["currency"] is None and r["total"] == 42.5


def test_ambiguous_currency_is_null():
    assert extract_text("Total: $5 and €6")["currency"] is None


def test_grounding_drops_hallucinated_values():
    rec = clean_record({"invoice_number": "INV-999", "supplier_name": "Acme Trading Ltd", "total": 999.99})
    out = grounded(rec, TEXT)
    assert out["invoice_number"] is None and out["total"] is None and out["supplier_name"] == "Acme Trading Ltd"
    assert set(out["_dropped"]) == {"invoice_number", "total"}


def test_spreadsheet_groups_multiple_invoices():
    t = {"sheet": "s", "columns": ["Invoice No", "Date", "Vendor", "Description", "Qty", "Price", "Line Total", "Total"],
         "rows": [["A1", "2024-01-02", "V", "x", 1, 5, 5, 15], ["A1", "2024-01-02", "V", "y", 2, 5, 10, 15],
                  ["A2", "2024-01-03", "V", "z", 1, 7, 7, 7]]}
    recs = extract_table(t)
    assert [r["invoice_number"] for r in recs] == ["A1", "A2"] and len(recs[0]["line_items"]) == 2


def test_unrecognised_sheet_falls_back_to_text():
    rr = ReadResult("=== sheet ===\nfoo\nTotal: 9.00", "spreadsheet", 1,
                    tables=[{"sheet": "s", "columns": ["foo"], "rows": [["bar"]]}])
    recs, engine = extract(rr)
    assert engine == "heuristic" and recs[0]["total"] == 9.0


def test_llm_failure_degrades_to_heuristic(monkeypatch):
    from app.extraction import llm, pipeline
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "extract_llm", lambda t: (_ for _ in ()).throw(RuntimeError("api down")))
    recs, engine = pipeline.extract(ReadResult(TEXT, "text", 1))
    assert engine == "heuristic" and recs[0]["total"] == 28.05


def test_llm_output_is_grounded(monkeypatch):
    from app.extraction import llm, pipeline
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "extract_llm", lambda t: [clean_record({"invoice_number": "FAKE-1", "total": 28.05, "line_items": []})])
    recs, engine = pipeline.extract(ReadResult(TEXT, "text", 1))
    assert engine == "llm" and recs[0]["invoice_number"] is None and recs[0]["total"] == 28.05
