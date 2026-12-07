import logging
from ..processing.readers import ReadResult
from . import llm
from .common import confidence, grounded
from .heuristic import extract_text
from .spreadsheet import extract_table

log = logging.getLogger(__name__)


def extract(read: ReadResult) -> tuple[list[dict], str]:
    """Return (records, engine). Records carry `confidence` and `_dropped`."""
    records, engine = [], "heuristic"
    if read.tables:
        for t in read.tables:
            records += extract_table(t)
        engine = "table"
        if not records:  # unrecognised layout -> fall back to text strategies
            records, engine = _from_text(read.text)
    else:
        records, engine = _from_text(read.text)
    for r in records:
        if engine != "table":
            grounded(r, read.text)
        r.setdefault("_dropped", [])
        r["confidence"] = confidence(r)
    return records, engine


def _from_text(text):
    if llm.available():
        try:
            recs = llm.extract_llm(text)
            if recs:
                return recs, "llm"
        except Exception as e:  # network/API failure -> degrade, don't fail the job
            log.warning("LLM extraction failed, using heuristic: %s", e)
    return [extract_text_safe(text)], "heuristic"


def extract_text_safe(text):
    from .heuristic import extract_text
    return extract_text(text)
