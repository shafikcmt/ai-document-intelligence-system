import datetime as dt
import json
from sqlalchemy import (Column, DateTime, ForeignKey, Integer, String, Text, Float,
                        Boolean, create_engine)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from .config import settings

_url = settings.database_url
if _url.startswith("postgres://"):  # normalise URLs from Heroku/Render style providers
    _url = _url.replace("postgres://", "postgresql+psycopg2://", 1)
elif _url.startswith("postgresql://"):
    _url = _url.replace("postgresql://", "postgresql+psycopg2://", 1)
kw = {"connect_args": {"check_same_thread": False}} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(_url, pool_pre_ping=True, **kw)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()


def now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    filename = Column(String(512), nullable=False)
    stored_path = Column(String(1024))
    file_type = Column(String(16), index=True)
    size_bytes = Column(Integer)
    sha256 = Column(String(64), index=True)
    status = Column(String(16), index=True, default="queued")  # queued|processing|done|failed|needs_review
    error = Column(Text)
    attempts = Column(Integer, default=0)
    page_count = Column(Integer, default=0)
    method = Column(String(32))  # text|ocr|spreadsheet|mixed
    extracted_text = Column(Text)
    embedding = Column(Text)  # JSON vector (pgvector column in production)
    created_at = Column(DateTime, default=now)
    updated_at = Column(DateTime, default=now, onupdate=now)
    processing_ms = Column(Integer)
    invoices = relationship("Invoice", back_populates="document", cascade="all,delete-orphan")
    history = relationship("ProcessingEvent", back_populates="document", cascade="all,delete-orphan")


class Invoice(Base):
    """One structured result. A spreadsheet/PDF may hold several invoices."""
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), index=True)
    invoice_number = Column(String(128), index=True)
    invoice_date = Column(String(32))
    supplier_name = Column(String(256), index=True)
    customer_name = Column(String(256))
    subtotal = Column(Float)
    tax = Column(Float)
    total = Column(Float)
    currency = Column(String(8))
    line_items = Column(Text, default="[]")  # JSON
    confidence = Column(Float)
    needs_review = Column(Boolean, default=False)
    corrected = Column(Boolean, default=False)
    document = relationship("Document", back_populates="invoices")
    errors = relationship("ValidationError", back_populates="invoice", cascade="all,delete-orphan")

    def to_dict(self):
        return {
            "id": self.id, "document_id": self.document_id,
            "invoice_number": self.invoice_number, "invoice_date": self.invoice_date,
            "supplier_name": self.supplier_name, "customer_name": self.customer_name,
            "subtotal": self.subtotal, "tax": self.tax, "total": self.total,
            "currency": self.currency, "line_items": json.loads(self.line_items or "[]"),
            "confidence": self.confidence, "needs_review": self.needs_review,
            "corrected": self.corrected,
            "validation_errors": [e.to_dict() for e in self.errors],
        }


class ValidationError(Base):
    __tablename__ = "validation_errors"
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), index=True)
    code = Column(String(64))
    field = Column(String(64))
    severity = Column(String(16))  # error|warning
    message = Column(Text)
    invoice = relationship("Invoice", back_populates="errors")

    def to_dict(self):
        return {"code": self.code, "field": self.field, "severity": self.severity, "message": self.message}


class ProcessingEvent(Base):
    __tablename__ = "processing_history"
    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), index=True)
    at = Column(DateTime, default=now)
    event = Column(String(32))
    detail = Column(Text)
    document = relationship("Document", back_populates="history")


def init_db(retries: int = 15):
    """Create tables; retry so a slow-starting DB or two workers racing don't crash startup."""
    import time
    for attempt in range(retries):
        try:
            Base.metadata.create_all(engine)
            return
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2)


def log_event(db, doc_id, event, detail=""):
    db.add(ProcessingEvent(document_id=doc_id, event=event, detail=detail[:2000]))
