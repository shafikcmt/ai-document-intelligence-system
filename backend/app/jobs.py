"""Background processing. A thread pool keeps the repo runnable with zero infra;
`submit()` is the single seam to replace with Celery/BullMQ + Redis for horizontal scaling."""
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from .config import settings
from .db import Document, Invoice, SessionLocal, ValidationError, log_event
from .extraction.pipeline import extract
from .processing.readers import UnreadableFile, read_file
from .search import doc_vector_json
from .validation import needs_review, validate

import json

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=settings.worker_threads)


def submit(doc_id: int):
    return _pool.submit(process_document, doc_id)


def _find_duplicate(db, rec, doc_id):
    if not rec.get("invoice_number"):
        return None
    q = select(Invoice.id).where(Invoice.invoice_number == rec["invoice_number"],
                                 Invoice.supplier_name == rec.get("supplier_name"),
                                 Invoice.document_id != doc_id)
    return db.execute(q).scalars().first()


def process_document(doc_id: int):
    t0 = time.time()
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc is None:
            return
        doc.status, doc.attempts, doc.error = "processing", (doc.attempts or 0) + 1, None
        log_event(db, doc_id, "started", f"attempt {doc.attempts}")
        db.commit()
        try:
            res = read_file(doc.stored_path)
            doc.extracted_text, doc.method, doc.page_count = res.text, res.method, res.pages
            doc.embedding = doc_vector_json(res.text)
            for w in res.warnings:
                log_event(db, doc_id, "warning", w)
            records, engine = extract(res)
            log_event(db, doc_id, "extracted", f"{len(records)} invoice(s) via {engine}")
            for old in list(doc.invoices):  # reprocessing replaces earlier results
                db.delete(old)
            db.flush()
            any_review = False
            for rec in records:
                issues = validate(rec, _find_duplicate(db, rec, doc_id))
                inv = Invoice(document_id=doc_id, confidence=rec.get("confidence"),
                              line_items=json.dumps(rec["line_items"]),
                              needs_review=needs_review(issues),
                              **{k: rec.get(k) for k in ("invoice_number", "invoice_date", "supplier_name",
                                                         "customer_name", "subtotal", "tax", "total", "currency")})
                inv.errors = [ValidationError(**i) for i in issues]
                any_review |= inv.needs_review
                db.add(inv)
            doc.status = "needs_review" if any_review or not records else "done"
        except UnreadableFile as e:  # permanent: bad input, retry won't help
            doc.status, doc.error = "failed", str(e)
        except Exception as e:
            log.exception("processing failed")
            doc.status, doc.error = "failed", f"{type(e).__name__}: {e}"
        doc.processing_ms = int((time.time() - t0) * 1000)
        log_event(db, doc_id, doc.status, doc.error or "")
        db.commit()
