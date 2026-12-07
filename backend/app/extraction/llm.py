"""Task 2: LLM extraction via Anthropic tool-use (forced JSON schema). Falls back to heuristics."""
import json
import logging
from ..config import settings
from .common import clean_record

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You extract invoice data from raw document text (OCR text can be noisy).
Rules:
- Return ONLY values that are explicitly present in the text. Never guess or compute missing values.
- If a field is absent, ambiguous, or unreadable, return null for it.
- Numbers are plain numbers without currency symbols or thousands separators.
- invoice_date must be ISO YYYY-MM-DD, or null if it cannot be determined unambiguously.
- currency is an ISO-4217 code, only if stated or unambiguous from a symbol.
- The text may contain several invoices; return one object per invoice.
- line_items: one entry per row with description, quantity, unit_price, amount (null if absent)."""

NUM = {"type": ["number", "null"]}
STR = {"type": ["string", "null"]}
TOOL = {
    "name": "record_invoices",
    "description": "Record the invoices found in the document.",
    "input_schema": {
        "type": "object",
        "properties": {"invoices": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "invoice_number": STR, "invoice_date": STR, "supplier_name": STR, "customer_name": STR,
                "subtotal": NUM, "tax": NUM, "total": NUM, "currency": STR,
                "line_items": {"type": "array", "items": {"type": "object", "properties": {
                    "description": STR, "quantity": NUM, "unit_price": NUM, "amount": NUM}}},
            },
            "required": ["invoice_number", "invoice_date", "supplier_name", "customer_name",
                         "subtotal", "tax", "total", "currency", "line_items"]}}},
        "required": ["invoices"],
    },
}
CHUNK_CHARS = 60000


def available() -> bool:
    return bool(settings.anthropic_api_key)


def extract_llm(text: str) -> list[dict]:
    import anthropic
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=120)
    results = []
    for i in range(0, len(text), CHUNK_CHARS):
        chunk = text[i:i + CHUNK_CHARS]
        resp = client.messages.create(
            model=settings.llm_model, max_tokens=4096, system=SYSTEM_PROMPT, temperature=0,
            tools=[TOOL], tool_choice={"type": "tool", "name": "record_invoices"},
            messages=[{"role": "user", "content": f"Document text:\n\n{chunk}"}])
        for block in resp.content:
            if block.type == "tool_use":
                results += [clean_record(r) for r in block.input.get("invoices", [])]
    return results
