"""Generate a labeled synthetic dataset (digital PDF, scanned PDF, PNG/JPG/TIFF with noise, XLSX, CSV,
corrupted files). Ground truth goes to labels.json. Deterministic via seed.
Usage: python eval/generate_dataset.py OUT_DIR [N]"""
import io
import json
import os
import random
import sys

import pandas as pd
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SUPPLIERS = ["Acme Trading Ltd", "Blue Ocean Supplies Ltd", "Dhaka Tech Enterprises", "Northwind Traders Co.",
             "Greenfield Foods Limited", "Summit Hardware Inc", "Pioneer Logistics Ltd", "Orbit Electronics Ltd"]
CUSTOMERS = ["Rahim Stores", "City Mart Bangladesh", "Alpha Consulting", "Zenith Retail", "Delta Clinic"]
PRODUCTS = ["Office Chair", "Laptop Stand", "USB-C Cable", "Printer Paper A4", "LED Monitor", "Keyboard",
            "Wireless Mouse", "Desk Lamp", "Notebook Pack", "HDMI Adapter"]
CUR = ["USD", "EUR", "BDT", "GBP"]


def make_invoice(rng, i, tax_rate=None, break_total=False):
    items = []
    for _ in range(rng.randint(2, 5)):
        q, u = rng.randint(1, 10), round(rng.uniform(5, 300), 2)
        items.append({"description": rng.choice(PRODUCTS), "quantity": q, "unit_price": u, "amount": round(q * u, 2)})
    sub = round(sum(x["amount"] for x in items), 2)
    rate = tax_rate if tax_rate is not None else rng.choice([0, 5, 10, 15])
    tax = round(sub * rate / 100, 2)
    total = round(sub + tax, 2)
    if break_total:
        total = round(total + rng.choice([10, 25, 100]), 2)
    return {"invoice_number": f"INV-{2024}{i:04d}", "invoice_date": f"2024-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            "supplier_name": rng.choice(SUPPLIERS), "customer_name": rng.choice(CUSTOMERS), "subtotal": sub,
            "tax": tax, "total": total, "currency": rng.choice(CUR), "line_items": items, "_rate": rate}


def lines_for(inv):
    L = [inv["supplier_name"], "INVOICE", f"Invoice No: {inv['invoice_number']}", f"Date: {inv['invoice_date']}",
         f"Supplier: {inv['supplier_name']}", f"Bill To: {inv['customer_name']}", f"Currency: {inv['currency']}", "",
         "Description | Qty | Unit Price | Amount"]
    for it in inv["line_items"]:
        L.append(f"{it['description']} | {it['quantity']} | {it['unit_price']:.2f} | {it['amount']:.2f}")
    L += ["", f"Subtotal: {inv['subtotal']:.2f}", f"Tax ({inv['_rate']}%): {inv['tax']:.2f}", f"Total: {inv['total']:.2f}"]
    return L


def pdf_digital(inv, path):
    c = canvas.Canvas(path, pagesize=A4)
    y = 800
    for l in lines_for(inv):
        c.drawString(50, y, l)
        y -= 18
    c.save()


def render_image(inv, rng, noisy=False):
    img = Image.new("RGB", (1240, 1000), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    y = 40
    for l in lines_for(inv):
        d.text((50, y), l, fill="black", font=font)
        y += 40
    if noisy:
        img = img.rotate(rng.uniform(-1.2, 1.2), fillcolor="white").filter(ImageFilter.GaussianBlur(1.1))
        px = img.load()
        for _ in range(6000):
            px[rng.randrange(img.width), rng.randrange(img.height)] = (rng.randrange(256),) * 3
    return img


def build(out, n=40, seed=7):
    rng = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    labels = {}

    def add(name, inv, **extra):
        labels[name] = {"expect": {k: v for k, v in inv.items() if not k.startswith("_")} if inv else None, **extra}

    for i in range(1, n + 1):
        kind = ["pdf", "pdf", "scan_pdf", "png", "jpg", "tiff", "noisy_png", "xlsx", "csv"][i % 9]
        bad = i % 11 == 0
        inv = make_invoice(rng, i, break_total=bad)
        base = f"inv_{i:03d}"
        flag = {"expect_review": bad}
        if kind == "pdf":
            pdf_digital(inv, f"{out}/{base}.pdf"); add(f"{base}.pdf", inv, **flag)
        elif kind == "scan_pdf":
            buf = io.BytesIO(); render_image(inv, rng).save(buf, "PDF", resolution=150)
            open(f"{out}/{base}.pdf", "wb").write(buf.getvalue()); add(f"{base}.pdf", inv, **flag)
        elif kind in ("png", "jpg", "tiff", "noisy_png"):
            ext = {"noisy_png": "png"}.get(kind, kind)
            render_image(inv, rng, noisy=(kind == "noisy_png")).save(f"{out}/{base}.{ext}")
            add(f"{base}.{ext}", inv, **flag)
        elif kind == "xlsx":
            rows = [{"Invoice Number": inv["invoice_number"], "Date": inv["invoice_date"], "Supplier": inv["supplier_name"],
                     "Customer": inv["customer_name"], "Currency": inv["currency"], "Description": it["description"],
                     "Qty": it["quantity"], "Unit Price": it["unit_price"], "Amount": it["amount"],
                     "Subtotal": inv["subtotal"], "Tax": inv["tax"], "Total": inv["total"]} for it in inv["line_items"]]
            with pd.ExcelWriter(f"{out}/{base}.xlsx") as w:
                pd.DataFrame(rows).to_excel(w, sheet_name="Invoice", index=False)
                pd.DataFrame({"note": ["second sheet, ignored"]}).to_excel(w, sheet_name="Notes", index=False)
            add(f"{base}.xlsx", inv, **flag)
        else:
            rows = [{"invoice_no": inv["invoice_number"], "invoice_date": inv["invoice_date"], "vendor": inv["supplier_name"],
                     "client": inv["customer_name"], "currency": inv["currency"], "item": it["description"], "qty": it["quantity"],
                     "price": it["unit_price"], "line total": it["amount"], "subtotal": inv["subtotal"], "tax": inv["tax"],
                     "total": inv["total"]} for it in inv["line_items"]]
            pd.DataFrame(rows).to_csv(f"{out}/{base}.csv", index=False); add(f"{base}.csv", inv, **flag)

    # failure scenarios
    open(f"{out}/corrupt.pdf", "wb").write(b"%PDF-1.4 garbage not really a pdf")
    open(f"{out}/corrupt.xlsx", "wb").write(b"PK\x03\x04broken")
    open(f"{out}/empty.csv", "wb").write(b"")
    for n_ in ("corrupt.pdf", "corrupt.xlsx", "empty.csv"):
        labels[n_] = {"expect": None, "expect_fail": True}
    # duplicate of inv_001 (same number+supplier) -> must be flagged
    first = next(k for k in labels if k.endswith(".pdf") and labels[k]["expect"])
    dup = labels[first]["expect"]
    pdf_digital({**dup, "_rate": 0}, f"{out}/zz_duplicate.pdf")
    labels["zz_duplicate.pdf"] = {"expect": dup, "expect_review": True, "duplicate_of": first}
    # missing fields (no invoice number/date): must be null + flagged, never invented
    c = canvas.Canvas(f"{out}/missing_fields.pdf", pagesize=A4)
    for k, l in enumerate(["Some Shop Ltd", "Receipt", "Thanks for shopping", "Total: 42.50"]):
        c.drawString(50, 800 - 18 * k, l)
    c.save()
    labels["missing_fields.pdf"] = {"expect": {"invoice_number": None, "invoice_date": None, "total": 42.5},
                                    "expect_review": True}
    json.dump(labels, open(f"{out}/labels.json", "w"), indent=1)
    return labels


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "../data/dataset"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    print(len(build(out, n)), "files ->", out)
