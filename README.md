# AI-Powered Document Intelligence System

Upload invoices, receipts, scans and spreadsheets (PDF, JPG, PNG, TIFF, XLSX, XLS, CSV). The system extracts text (text layer or OCR), pulls out structured invoice data with an LLM (or a deterministic fallback), validates the numbers, flags records for manual review, and makes everything searchable through a REST API and a React UI.

| Task | Where |
|---|---|
| 1 Document processing | `backend/app/processing/readers.py` |
| 2 AI extraction | `backend/app/extraction/` (`llm.py`, `heuristic.py`, `spreadsheet.py`, `pipeline.py`) |
| 3 Validation | `backend/app/validation.py` |
| 4 REST API + background jobs | `backend/app/main.py`, `backend/app/jobs.py` |
| 5 DB + search | `backend/app/db.py`, `backend/app/search.py`, `docs/schema.sql` |
| 6 Frontend (Next.js) | `frontend/` |
| 7 Tests + evaluation | `backend/tests/`, `backend/eval/`, `docs/evaluation.md` |

Docs: [architecture](docs/architecture.md) · [schema](docs/schema.sql) · [evaluation](docs/evaluation.md) · [AI disclosure](docs/ai-disclosure.md) · [prompts](docs/prompts/extraction_prompt.md)

## Quick start (Docker)
```bash
# optional: copy .env.example to .env and add ANTHROPIC_API_KEY (works without it)
docker compose up --build
```
UI: http://localhost:3000 · API docs: http://localhost:8000/docs

## Local development
```bash
# backend (needs the tesseract binary: apt install tesseract-ocr)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload            # SQLite by default

# frontend
cd frontend && npm install && npm run dev
```

## Tests and evaluation
```bash
cd backend
pytest -q
python eval/generate_dataset.py ../data/dataset 40
python eval/run_eval.py ../data/dataset ../docs/eval_results.json
```

## API
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/documents` | Upload one or many files (returns 202, processed in the background) |
| GET | `/api/documents` | List and filter: `status`, `file_type`, `supplier`, `invoice_number`, `needs_review`, `q` |
| GET | `/api/documents/{id}` | Extracted results, validation errors, processing history (`?include_text=true`) |
| GET | `/api/documents/{id}/status` | Lightweight status polling |
| POST | `/api/documents/{id}/reprocess` | Re-run one document |
| POST | `/api/documents/reprocess-failed` | Re-queue all failed jobs |
| PATCH | `/api/invoices/{id}` | Manual correction, which re-validates |
| GET | `/api/search?q=&mode=keyword\|semantic\|hybrid` | Search |
| GET | `/api/stats` | Counts and average time |

## Extraction output
```json
{"invoice_number":"INV-1","invoice_date":"2024-03-15","supplier_name":"Acme Ltd","customer_name":null,
 "subtotal":25.5,"tax":2.55,"total":28.05,"currency":"USD",
 "line_items":[{"description":"Widget","quantity":2,"unit_price":10.0,"amount":20.0}],
 "confidence":0.9,"needs_review":false,"validation_errors":[]}
```
Unknown values are `null`. A grounding guard also drops any value the model returns that doesn't appear in the source text.

## Validation rules
Missing required or optional fields, negative or zero values, line `qty × unit ≠ amount`, line sum ≠ subtotal, `subtotal + tax ≠ total`, duplicate invoice (same number and supplier), and low confidence. Any error-level issue sets `needs_review`.

## Configuration (`.env`)
`ANTHROPIC_API_KEY` (optional), `LLM_MODEL`, `API_KEY` (optional auth), `MAX_UPLOAD_MB`, `WORKER_THREADS`, `DATABASE_URL`.

## Honest limitations
- The evaluation set is **synthetic**; see the caveat in [docs/evaluation.md](docs/evaluation.md). The LLM path was not measured there.
- Background jobs run in an in-process thread pool. Queued jobs don't survive a restart. `jobs.submit()` is the seam for Celery/BullMQ + Redis.
- Semantic search uses hashed n-gram embeddings (offline and deterministic). Swap `search.embed()` for a real model plus pgvector for better recall.
- Migrations use `create_all`. Add Alembic for production.
