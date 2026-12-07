import os
import pytest
from app.processing.readers import UnreadableFile, read_file, preprocess


def test_digital_pdf_text(dataset):
    d, labels = dataset
    name = next(k for k, v in labels.items() if k.endswith(".pdf") and v["expect"] and "inv_" in k)
    r = read_file(os.path.join(d, name))
    assert r.method in ("text", "ocr") and "Invoice" in r.text or "INVOICE" in r.text


def test_digital_pdf_uses_text_layer_not_ocr(tmp_path):
    from reportlab.pdfgen import canvas
    p = tmp_path / "a.pdf"
    c = canvas.Canvas(str(p)); c.drawString(50, 800, "Invoice No: INV-1  Total: 10.00 digital text layer"); c.save()
    assert read_file(str(p)).method == "text"


def test_multipage_pdf(tmp_path):
    from reportlab.pdfgen import canvas
    p = tmp_path / "m.pdf"
    c = canvas.Canvas(str(p))
    for i in range(30):
        c.drawString(50, 800, f"Page content number {i} with enough text to count as digital"); c.showPage()
    c.save()
    r = read_file(str(p))
    assert r.pages == 30 and "--- page 30 ---" in r.text


def test_scanned_pdf_and_images_use_ocr(dataset):
    d, labels = dataset
    imgs = [k for k in labels if k.endswith((".png", ".jpg", ".tiff"))]
    assert imgs
    r = read_file(os.path.join(d, imgs[0]))
    assert r.method == "ocr" and "Total" in r.text


def test_corrupted_files_raise(tmp_path):
    bad = tmp_path / "x.pdf"; bad.write_bytes(b"%PDF-1.4 junk")
    with pytest.raises(UnreadableFile):
        read_file(str(bad))
    bad2 = tmp_path / "x.png"; bad2.write_bytes(b"not an image")
    with pytest.raises(UnreadableFile):
        read_file(str(bad2))
    empty = tmp_path / "e.csv"; empty.write_bytes(b"")
    with pytest.raises(UnreadableFile):
        read_file(str(empty))


def test_unsupported_type(tmp_path):
    p = tmp_path / "a.docx"; p.write_bytes(b"x")
    with pytest.raises(UnreadableFile):
        read_file(str(p))


def test_excel_multiple_sheets(tmp_path):
    import pandas as pd
    p = tmp_path / "m.xlsx"
    with pd.ExcelWriter(p) as w:
        pd.DataFrame({"Invoice Number": ["A1"], "Total": [10]}).to_excel(w, sheet_name="One", index=False)
        pd.DataFrame({"Invoice Number": ["B2"], "Total": [20]}).to_excel(w, sheet_name="Two", index=False)
    r = read_file(str(p))
    assert [t["sheet"] for t in r.tables] == ["One", "Two"]


def test_csv_semicolon_delimiter(tmp_path):
    p = tmp_path / "a.csv"; p.write_text("Invoice Number;Total\nA1;10\nA2;20\n")
    assert len(read_file(str(p)).tables[0]["rows"]) == 2


def test_preprocess_upscales_small_images():
    from PIL import Image
    assert min(preprocess(Image.new("RGB", (300, 200), "white")).size) >= 1000
