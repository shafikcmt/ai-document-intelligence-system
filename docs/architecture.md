# Architecture

```mermaid
flowchart LR
  UI[Next.js UI] -->|multipart upload / polling| API[FastAPI REST API]
  API -->|store file, enqueue| Q[(Job queue<br/>thread pool → Celery/Redis)]
  API <--> DB[(PostgreSQL / SQLite)]
  Q --> W[Worker: process_document]
  W --> R[Readers]
  R -->|digital PDF| T[PyMuPDF text layer]
  R -->|scanned PDF / image / TIFF| O[OpenCV-style preprocess + Tesseract OCR]
  R -->|XLSX/XLS/CSV| S[pandas / openpyxl / xlrd]
  W --> E[Extraction]
  E -->|text| L[LLM tool-use JSON schema] -.fails/no key.-> H[Heuristic extractor]
  E -->|tables| M[Column-alias mapper]
  E --> G[Grounding guard<br/>value must appear in source]
  W --> V[Validation rules]
  V --> DB
  W --> EMB[Hashed n-gram embedding] --> DB
```

## Flow
1. `POST /api/documents` validates extension and size, sanitises the filename, stores the file under a UUID name, inserts a `queued` row and enqueues a job. It returns `202` immediately.
2. The worker reads the file page by page, so a ~1000-page PDF does not load into memory at once. Pages with a text layer are read directly. Pages without one are rasterised and OCR'd. Spreadsheets keep every sheet.
3. Extraction runs the LLM with a forced tool schema and `temperature=0`. Without a key, or on an API error, it falls back to the deterministic extractor. Spreadsheets use column-alias mapping, grouped per invoice number.
4. The **grounding guard** discards any scalar the model returns that does not literally appear in the source text. This is the "never invent values" mechanism.
5. Validation writes `validation_errors` rows. Any `error` severity, or confidence below 0.5, sets `needs_review`.
6. The UI polls the list while any job is in flight. Users inspect results, edit them (`PATCH /api/invoices/{id}`, which re-validates) and search.

## Design decisions
| Decision | Reason |
|---|---|
| FastAPI + Python | OCR, pandas and LLM SDKs are all Python-native. Async upload handling is built in. |
| Thread pool behind `jobs.submit()` | The repo runs with zero infra. That one function is the only seam to replace with Celery/BullMQ + Redis for multi-node scale. |
| Postgres (SQLite for dev/tests) | One store for metadata, text and JSON. The schema ports to `JSONB` + `pgvector`. |
| Hashed n-gram embeddings | Offline and deterministic, with no model download. It is lexical-semantic, so it is weaker than a transformer model. `embed()` is a drop-in swap point. |
| Heuristic fallback | The system still works and is testable without an API key. Failures degrade; they don't abort the job. |

## Security and reliability
- Extension allow-list, size cap, UUID storage names, filename sanitisation, non-root container.
- Optional `X-API-Key`, per-IP rate limit, CORS allow-list, and secrets only via environment variables.
- Permanent failures (corrupt file) are marked `failed` with a reason. They are retried on demand via `/reprocess` or `/reprocess-failed`. Every transition is stored in `processing_history`.
- LLM calls have a timeout, and any error falls back to the heuristic extractor.

## Known limits
- The in-process thread pool loses queued jobs if the server restarts. Production should use a durable queue (see the seam above).
- Embeddings are loaded in Python for search, which is fine for thousands of docs. Use pgvector ANN at larger scale.
