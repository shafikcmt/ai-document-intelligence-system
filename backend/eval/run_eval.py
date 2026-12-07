"""Measure actual extraction accuracy, timing, success/failure rate against labels.json.
Usage: python eval/run_eval.py DATASET_DIR [OUT_JSON]   (uses LLM if ANTHROPIC_API_KEY is set)"""
import json
import os
import statistics
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.extraction import llm  # noqa: E402
from app.extraction.pipeline import extract  # noqa: E402
from app.processing.readers import UnreadableFile, read_file  # noqa: E402
from app.validation import needs_review, validate  # noqa: E402

SCALARS = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency"]


def same(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.011
    return str(a).strip().lower() == str(b).strip().lower()


def run(ds, out_json=None):
    labels = json.load(open(f"{ds}/labels.json"))
    field_ok, field_n = defaultdict(int), defaultdict(int)
    li_ok = li_n = 0
    times, per_type = [], defaultdict(lambda: [0, 0])
    ok_docs = fail_docs = 0
    expected_fail = detected_fail = 0
    rev_tp = rev_fp = rev_fn = rev_tn = 0
    seen = {}
    engine_used = set()
    details = []
    for name in sorted(labels):
        lab, ext = labels[name], os.path.splitext(name)[1]
        t0 = time.time()
        try:
            res = read_file(f"{ds}/{name}")
            recs, engine = extract(res)
            engine_used.add(engine)
            failed = False
        except UnreadableFile as e:
            recs, failed, err = [], True, str(e)
        dt = time.time() - t0
        times.append(dt)
        if lab.get("expect_fail"):
            expected_fail += 1
            detected_fail += failed
            details.append({"file": name, "expected_failure": True, "handled": failed})
            continue
        per_type[ext][1] += 1
        if failed or not recs:
            fail_docs += 1
            details.append({"file": name, "failed": True})
            continue
        ok_docs += 1
        rec = recs[0]
        exp = lab["expect"]
        dup = None
        key = (rec.get("invoice_number"), rec.get("supplier_name"))
        if key in seen and key[0]:
            dup = seen[key]
        seen[key] = name
        issues = validate(rec, dup)
        flagged = needs_review(issues)
        should = lab.get("expect_review", False)
        rev_tp += flagged and should; rev_fp += flagged and not should
        rev_fn += (not flagged) and should; rev_tn += (not flagged) and not should
        good = True
        for f in SCALARS:
            if f in exp:
                field_n[f] += 1
                m = same(rec.get(f), exp[f])
                field_ok[f] += m
                good &= m
        if "line_items" in (exp or {}):
            li_n += 1
            got = [(round(x["quantity"] or 0), round(x["amount"] or 0, 2)) for x in rec["line_items"]]
            want = [(x["quantity"], round(x["amount"], 2)) for x in exp["line_items"]]
            li_ok += got == want
        per_type[ext][0] += good
        details.append({"file": name, "all_fields_correct": good, "flagged_review": flagged})
    tot_ok, tot_n = sum(field_ok.values()), sum(field_n.values())
    docs_n = ok_docs + fail_docs
    report = {
        "engine": "llm+heuristic" if llm.available() else "heuristic (no LLM key)",
        "documents_total": len(labels),
        "field_accuracy": {f: round(field_ok[f] / field_n[f], 4) for f in field_n},
        "overall_field_accuracy": round(tot_ok / tot_n, 4) if tot_n else None,
        "line_item_exact_match": round(li_ok / li_n, 4) if li_n else None,
        "document_exact_accuracy_by_type": {k: f"{v[0]}/{v[1]}" for k, v in per_type.items()},
        "document_success_rate": round(ok_docs / docs_n, 4) if docs_n else None,
        "document_failure_rate": round(fail_docs / docs_n, 4) if docs_n else None,
        "corrupted_files_handled_gracefully": f"{detected_fail}/{expected_fail}",
        "review_flagging": {"tp": rev_tp, "fp": rev_fp, "fn": rev_fn, "tn": rev_tn},
        "processing_time_s": {"mean": round(statistics.mean(times), 3), "median": round(statistics.median(times), 3),
                              "p95": round(sorted(times)[int(len(times) * .95) - 1], 3), "max": round(max(times), 3),
                              "total": round(sum(times), 2)},
        "details": details,
    }
    if out_json:
        json.dump(report, open(out_json, "w"), indent=1)
    return report


if __name__ == "__main__":
    r = run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps({k: v for k, v in r.items() if k != "details"}, indent=1))
