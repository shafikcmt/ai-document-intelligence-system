-- PostgreSQL schema (SQLAlchemy models in backend/app/db.py create the same tables automatically)
CREATE TABLE documents (
  id SERIAL PRIMARY KEY, filename VARCHAR(512) NOT NULL, stored_path VARCHAR(1024),
  file_type VARCHAR(16), size_bytes INT, sha256 VARCHAR(64),
  status VARCHAR(16) DEFAULT 'queued',            -- queued|processing|done|needs_review|failed
  error TEXT, attempts INT DEFAULT 0, page_count INT DEFAULT 0, method VARCHAR(32),
  extracted_text TEXT, embedding TEXT,            -- production: embedding vector(512) + ivfflat/hnsw index (pgvector)
  processing_ms INT, created_at TIMESTAMP DEFAULT now(), updated_at TIMESTAMP DEFAULT now());
CREATE INDEX ix_documents_status ON documents(status);
CREATE INDEX ix_documents_sha256 ON documents(sha256);
CREATE INDEX ix_documents_type ON documents(file_type);

CREATE TABLE invoices (
  id SERIAL PRIMARY KEY, document_id INT REFERENCES documents(id) ON DELETE CASCADE,
  invoice_number VARCHAR(128), invoice_date VARCHAR(32), supplier_name VARCHAR(256), customer_name VARCHAR(256),
  subtotal DOUBLE PRECISION, tax DOUBLE PRECISION, total DOUBLE PRECISION, currency VARCHAR(8),
  line_items TEXT DEFAULT '[]',                   -- JSON; production: JSONB
  confidence DOUBLE PRECISION, needs_review BOOLEAN DEFAULT false, corrected BOOLEAN DEFAULT false);
CREATE INDEX ix_invoices_doc ON invoices(document_id);
CREATE INDEX ix_invoices_number ON invoices(invoice_number);
CREATE INDEX ix_invoices_supplier ON invoices(supplier_name);

CREATE TABLE validation_errors (
  id SERIAL PRIMARY KEY, invoice_id INT REFERENCES invoices(id) ON DELETE CASCADE,
  code VARCHAR(64), field VARCHAR(64), severity VARCHAR(16), message TEXT);

CREATE TABLE processing_history (
  id SERIAL PRIMARY KEY, document_id INT REFERENCES documents(id) ON DELETE CASCADE,
  at TIMESTAMP DEFAULT now(), event VARCHAR(32), detail TEXT);
