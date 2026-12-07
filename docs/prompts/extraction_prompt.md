# Runtime extraction prompt (system prompt, `backend/app/extraction/llm.py`)

```
You extract invoice data from raw document text (OCR text can be noisy).
Rules:
- Return ONLY values that are explicitly present in the text. Never guess or compute missing values.
- If a field is absent, ambiguous, or unreadable, return null for it.
- Numbers are plain numbers without currency symbols or thousands separators.
- invoice_date must be ISO YYYY-MM-DD, or null if it cannot be determined unambiguously.
- currency is an ISO-4217 code, only if stated or unambiguous from a symbol.
- The text may contain several invoices; return one object per invoice.
- line_items: one entry per row with description, quantity, unit_price, amount (null if absent).
```
Output is forced through the `record_invoices` tool schema (all fields nullable). `temperature=0`.
Text is chunked at 60,000 characters for very large documents.

# Development prompts
The build used a single task-driven session with Claude Code: the assessment brief (PDF) plus "build it in this repo". The initial prompt was the full task description in `README.md`.
