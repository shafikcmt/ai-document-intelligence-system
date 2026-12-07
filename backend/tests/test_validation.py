from app.validation import validate, needs_review

GOOD = {"invoice_number": "A1", "invoice_date": "2024-01-01", "supplier_name": "S", "customer_name": "C",
        "subtotal": 100.0, "tax": 10.0, "total": 110.0, "currency": "USD", "confidence": 0.9,
        "line_items": [{"description": "x", "quantity": 2, "unit_price": 50.0, "amount": 100.0}]}
codes = lambda r, **k: {i["code"] for i in validate(r, **k)}


def test_clean_invoice_passes():
    assert validate(GOOD) == [] and not needs_review([])


def test_missing_required():
    r = {**GOOD, "invoice_number": None}
    assert "missing_field" in codes(r) and needs_review(validate(r))


def test_missing_optional_is_warning_only():
    iss = validate({**GOOD, "customer_name": None})
    assert not needs_review(iss) and iss[0]["severity"] == "warning"


def test_total_mismatch():
    assert "total_mismatch" in codes({**GOOD, "total": 120.0})


def test_subtotal_vs_line_items():
    assert "subtotal_mismatch" in codes({**GOOD, "subtotal": 90.0, "total": 100.0})


def test_line_item_arithmetic():
    r = {**GOOD, "line_items": [{"description": "x", "quantity": 2, "unit_price": 50.0, "amount": 90.0}]}
    assert "line_item_mismatch" in codes(r)


def test_negative_and_zero():
    assert "negative_value" in codes({**GOOD, "tax": -1.0})
    assert "zero_total" in codes({**GOOD, "total": 0})


def test_duplicate():
    assert "duplicate_invoice" in codes(GOOD, duplicate_of=5)


def test_low_confidence_forces_review():
    assert needs_review(validate({**GOOD, "confidence": 0.2}))


def test_rounding_tolerance():
    assert validate({**GOOD, "total": 110.01}) == []
