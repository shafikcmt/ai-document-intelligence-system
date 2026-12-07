import os

def _upload(client, path, name=None):
    with open(path, "rb") as f:
        r = client.post("/api/documents", files=[("files", (name or os.path.basename(path), f))])
    assert r.status_code == 202
    return r.json()["documents"][0]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_upload_process_and_fetch(client, dataset):
    d, labels = dataset
    name = next(k for k in labels if k.endswith(".csv"))
    doc = _upload(client, f"{d}/{name}")
    res = client.get(f"/api/documents/{doc['id']}").json()
    assert res["status"] in ("done", "needs_review") and res["invoices"][0]["total"] == labels[name]["expect"]["total"]
    assert client.get(f"/api/documents/{doc['id']}/status").json()["status"] == res["status"]
    assert [h["event"] for h in res["history"]][0] == "uploaded"


def test_multi_upload_and_listing_filters(client, dataset):
    d, labels = dataset
    files = [("files", (n, open(f"{d}/{n}", "rb"))) for n in [k for k in labels if k.endswith((".csv", ".xlsx"))][:3]]
    r = client.post("/api/documents", files=files)
    assert len(r.json()["documents"]) == 3
    assert client.get("/api/documents", params={"file_type": "csv"}).json()["total"] >= 1


def test_rejects_unsupported_type(client):
    r = client.post("/api/documents", files=[("files", ("evil.exe", b"MZ"))])
    assert "unsupported" in r.json()["documents"][0]["error"]


def test_path_traversal_filename_sanitised(client):
    r = client.post("/api/documents", files=[("files", ("../../etc/x.csv", b"Invoice Number,Total\nA,1\n"))])
    assert "/" not in r.json()["documents"][0]["filename"]


def test_corrupted_file_fails_then_reprocess(client, tmp_path):
    p = tmp_path / "bad.pdf"; p.write_bytes(b"%PDF junk")
    doc = _upload(client, str(p))
    assert client.get(f"/api/documents/{doc['id']}").json()["status"] == "failed"
    r = client.post("/api/documents/reprocess-failed")
    assert doc["id"] in r.json()["requeued"]
    assert client.get(f"/api/documents/{doc['id']}").json()["attempts"] == 2
    assert client.post("/api/documents/99999/reprocess").status_code == 404


def test_correction_revalidates(client, tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("Invoice Number,Date,Supplier,Subtotal,Tax,Total\nZ1,2024-01-01,Sup,100,10,150\n")
    doc = _upload(client, str(p))
    inv = client.get(f"/api/documents/{doc['id']}").json()["invoices"][0]
    assert inv["needs_review"] and any(e["code"] == "total_mismatch" for e in inv["validation_errors"])
    fixed = client.patch(f"/api/invoices/{inv['id']}", json={"total": 110.0}).json()
    assert fixed["corrected"] and not any(e["code"] == "total_mismatch" for e in fixed["validation_errors"])


def test_duplicate_detected(client, tmp_path):
    for n in ("a", "b"):
        p = tmp_path / f"{n}.csv"
        p.write_text("Invoice Number,Date,Supplier,Subtotal,Tax,Total\nDUP9,2024-01-01,SupDup,10,1,11\n")
        doc = _upload(client, str(p))
    inv = client.get(f"/api/documents/{doc['id']}").json()["invoices"][0]
    assert any(e["code"] == "duplicate_invoice" for e in inv["validation_errors"])


def test_search_modes(client, tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("Invoice Number,Supplier,Description,Total\nQ77,Zebra Stationery,Fountain pens,5\n")
    _upload(client, str(p))
    assert client.get("/api/search", params={"q": "zebra", "mode": "keyword"}).json()["results"]
    assert client.get("/api/search", params={"q": "fountain pen", "mode": "semantic"}).json()["results"]
    assert client.get("/api/search", params={"q": "x", "mode": "bogus"}).status_code == 422


def test_delete(client, tmp_path):
    p = tmp_path / "d.csv"; p.write_text("Invoice Number,Total\nD1,1\n")
    doc = _upload(client, str(p))
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404


def test_api_key_enforced(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "api_key", "secret")
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"x-api-key": "secret"}).status_code == 200


def test_rate_limit(client, monkeypatch):
    from app.config import settings
    from app import main
    main._hits.clear()
    monkeypatch.setattr(settings, "rate_limit_per_min", 3)
    codes = [client.get("/api/stats").status_code for _ in range(5)]
    assert codes[-1] == 429
    main._hits.clear()
