import hashlib
import json
import os
import re
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import or_, select, func
from sqlalchemy.orm import Session

from . import jobs
from .config import ALLOWED_EXT, settings
from .db import Document, Invoice, ValidationError, SessionLocal, init_db, log_event
from .search import cosine, embed
from .validation import needs_review, validate

MAGIC = {".pdf": [b"%PDF"], ".png": [b"\x89PNG"], ".jpg": [b"\xff\xd8"], ".jpeg": [b"\xff\xd8"],
         ".tif": [b"II*\x00", b"MM\x00*"], ".tiff": [b"II*\x00", b"MM\x00*"],
         ".xlsx": [b"PK"], ".xls": [b"\xd0\xcf\x11\xe0"]}


@asynccontextmanager
async def lifespan(app):
    init_db()
    os.makedirs(settings.upload_dir, exist_ok=True)
    yield


app = FastAPI(title="AI Document Intelligence API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_methods=["*"], allow_headers=["*"])

_hits: dict = defaultdict(deque)


@app.middleware("http")
async def security(request: Request, call_next):
    if request.url.path.startswith("/api"):
        if settings.api_key and request.headers.get("x-api-key") != settings.api_key:
            return JSONResponse({"detail": "invalid or missing API key"}, status_code=401)
        ip, q, t = request.client.host if request.client else "?", None, time.time()
        q = _hits[ip]
        while q and q[0] < t - 60:
            q.popleft()
        if len(q) >= settings.rate_limit_per_min:
            return JSONResponse({"detail": "rate limit exceeded"}, status_code=429)
        q.append(t)
    return await call_next(request)


def get_db():
    with SessionLocal() as db:
        yield db


def doc_summary(d: Document):
    return {"id": d.id, "filename": d.filename, "file_type": d.file_type, "status": d.status,
            "error": d.error, "attempts": d.attempts, "page_count": d.page_count, "method": d.method,
            "size_bytes": d.size_bytes, "processing_ms": d.processing_ms,
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "invoice_count": len(d.invoices),
            "needs_review": any(i.needs_review for i in d.invoices)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/documents", status_code=202)
async def upload(files: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    out = []
    for f in files:
        name = re.sub(r"[^\w.\- ]", "_", os.path.basename(f.filename or "unnamed"))
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_EXT:
            out.append({"filename": name, "error": f"unsupported type '{ext}'"})
            continue
        data = await f.read(settings.max_upload_mb * 1024 * 1024 + 1)
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            out.append({"filename": name, "error": f"file exceeds {settings.max_upload_mb} MB"})
            continue
        if ext != ".csv" and ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
            # still stored & processed so the user sees a 'failed: corrupted' record, not silence
            pass
        sha = hashlib.sha256(data).hexdigest()
        path = os.path.join(settings.upload_dir, f"{uuid.uuid4().hex}{ext}")
        with open(path, "wb") as fh:
            fh.write(data)
        doc = Document(filename=name, stored_path=path, file_type=ext.lstrip("."), size_bytes=len(data),
                       sha256=sha, status="queued")
        db.add(doc)
        db.flush()
        log_event(db, doc.id, "uploaded", f"{len(data)} bytes")
        db.commit()
        jobs.submit(doc.id)
        out.append({"id": doc.id, "filename": name, "status": "queued"})
    return {"documents": out}


@app.get("/api/documents")
def list_documents(status: str | None = None, file_type: str | None = None, supplier: str | None = None,
                   invoice_number: str | None = None, q: str | None = None, needs_review: bool | None = None,
                   limit: int = Query(50, le=200), offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(Document)
    if status:
        stmt = stmt.where(Document.status == status)
    if file_type:
        stmt = stmt.where(Document.file_type == file_type.lower())
    if supplier:
        stmt = stmt.where(Document.invoices.any(Invoice.supplier_name.ilike(f"%{supplier}%")))
    if invoice_number:
        stmt = stmt.where(Document.invoices.any(Invoice.invoice_number == invoice_number))
    if needs_review is not None:
        stmt = stmt.where(Document.invoices.any(Invoice.needs_review == needs_review))
    if q:
        stmt = stmt.where(or_(Document.filename.ilike(f"%{q}%"), Document.extracted_text.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Document.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [doc_summary(d) for d in rows]}


def _doc_or_404(db, doc_id):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "document not found")
    return d


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int, include_text: bool = False, db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id)
    res = doc_summary(d)
    res["invoices"] = [i.to_dict() for i in d.invoices]
    res["history"] = [{"at": h.at.isoformat(), "event": h.event, "detail": h.detail} for h in d.history]
    if include_text:
        res["extracted_text"] = d.extracted_text
    return res


@app.get("/api/documents/{doc_id}/status")
def get_status(doc_id: int, db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id)
    return {"id": d.id, "status": d.status, "error": d.error, "attempts": d.attempts,
            "processing_ms": d.processing_ms}


@app.post("/api/documents/{doc_id}/reprocess", status_code=202)
def reprocess(doc_id: int, db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id)
    if d.status in ("queued", "processing"):
        raise HTTPException(409, "document is already being processed")
    d.status = "queued"
    log_event(db, d.id, "reprocess_requested")
    db.commit()
    jobs.submit(d.id)
    return {"id": d.id, "status": "queued"}


@app.post("/api/documents/reprocess-failed", status_code=202)
def reprocess_failed(db: Session = Depends(get_db)):
    ids = db.scalars(select(Document.id).where(Document.status == "failed")).all()
    for i in ids:
        d = db.get(Document, i)
        d.status = "queued"
        log_event(db, i, "reprocess_requested")
    db.commit()
    for i in ids:
        jobs.submit(i)
    return {"requeued": ids}


@app.delete("/api/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    d = _doc_or_404(db, doc_id)
    if d.stored_path and os.path.exists(d.stored_path):
        os.remove(d.stored_path)
    db.delete(d)
    db.commit()


class Correction(BaseModel):
    invoice_number: str | None = None
    invoice_date: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    currency: str | None = None
    line_items: list[dict] | None = None


@app.get("/api/invoices/{inv_id}")
def get_invoice(inv_id: int, db: Session = Depends(get_db)):
    inv = db.get(Invoice, inv_id)
    if not inv:
        raise HTTPException(404, "invoice not found")
    return inv.to_dict()


@app.patch("/api/invoices/{inv_id}")
def correct_invoice(inv_id: int, body: Correction, db: Session = Depends(get_db)):
    inv = db.get(Invoice, inv_id)
    if not inv:
        raise HTTPException(404, "invoice not found")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        if k == "line_items":
            inv.line_items = json.dumps(v)
        else:
            setattr(inv, k, v)
    inv.corrected = True
    rec = inv.to_dict()
    dup = db.scalars(select(Invoice.id).where(Invoice.invoice_number == inv.invoice_number,
                                              Invoice.supplier_name == inv.supplier_name,
                                              Invoice.id != inv.id)).first() if inv.invoice_number else None
    rec["confidence"] = 1.0  # human-verified
    issues = validate(rec, dup)
    inv.errors = [ValidationError(**i) for i in issues]
    inv.needs_review = needs_review(issues)
    doc = inv.document
    doc.status = "needs_review" if any(i.needs_review for i in doc.invoices) else "done"
    log_event(db, doc.id, "corrected", ", ".join(changes))
    db.commit()
    return inv.to_dict()


@app.get("/api/search")
def search(q: str, mode: str = Query("hybrid", pattern="^(keyword|semantic|hybrid)$"),
           limit: int = Query(20, le=100), db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.embedding.isnot(None))).all()
    qv, ql, scored = embed(q), q.lower(), []
    for d in docs:
        kw = 1.0 if ql in (d.extracted_text or "").lower() or ql in d.filename.lower() or any(
            ql in (i.invoice_number or "").lower() or ql in (i.supplier_name or "").lower() for i in d.invoices) else 0.0
        sem = cosine(qv, json.loads(d.embedding))
        score = {"keyword": kw, "semantic": sem, "hybrid": 0.6 * kw + 0.4 * sem}[mode]
        if (mode == "keyword" and kw) or (mode != "keyword" and score > 0.05):
            scored.append((score, d))
    scored.sort(key=lambda x: -x[0])
    return {"query": q, "mode": mode,
            "results": [{**doc_summary(d), "score": round(s, 4)} for s, d in scored[:limit]]}


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    rows = dict(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    total = sum(rows.values())
    return {"total": total, "by_status": rows,
            "avg_processing_ms": db.scalar(select(func.avg(Document.processing_ms)))}
