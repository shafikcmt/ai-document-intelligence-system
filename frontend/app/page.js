"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

const COLORS = { queued: "#94a3b8", processing: "#2563eb", done: "#16a34a", needs_review: "#d97706", failed: "#dc2626" };
const LABEL = { needs_review: "needs review" };
const FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency"];
const NUMERIC = new Set(["subtotal", "tax", "total"]);

const Pill = ({ s }) => <span className="pill" style={{ background: COLORS[s] || "#999" }}>{LABEL[s] || s}</span>;

export default function Home() {
  const [docs, setDocs] = useState([]);
  const [filter, setFilter] = useState({ status: "", q: "" });
  const [selected, setSelected] = useState(null);
  const [searchQ, setSearchQ] = useState("");
  const [mode, setMode] = useState("hybrid");
  const [results, setResults] = useState(null);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const fileRef = useRef();

  const refresh = useCallback(async () => {
    try {
      const p = Object.fromEntries(Object.entries(filter).filter(([, v]) => v));
      setDocs((await api.list({ ...p, limit: 100 })).items);
    } catch (e) { setMsg({ text: e.message, err: true }); }
  }, [filter]);

  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => {
    const active = docs.some((d) => d.status === "queued" || d.status === "processing");
    if (!active) return;
    const t = setInterval(refresh, 1500);
    return () => clearInterval(t);
  }, [docs, refresh]);

  const upload = async (files) => {
    if (!files?.length) return;
    setBusy(true);
    try {
      const r = await api.upload(files);
      const bad = r.documents.filter((d) => d.error);
      setMsg(bad.length ? { text: bad.map((b) => `${b.filename}: ${b.error}`).join("; "), err: true }
                        : { text: `${r.documents.length} file(s) queued for processing` });
      refresh();
    } catch (e) { setMsg({ text: e.message, err: true }); }
    setBusy(false);
    if (fileRef.current) fileRef.current.value = "";
  };

  const open = async (id) => setSelected(await api.get(id));
  const doSearch = async (e) => {
    e.preventDefault();
    setResults(searchQ ? (await api.search(searchQ, mode)).results : null);
  };
  const c = docs.reduce((a, d) => ({ ...a, [d.status]: (a[d.status] || 0) + 1 }), {});
  const inflight = (c.queued || 0) + (c.processing || 0);
  const finished = docs.length - inflight;

  return (
    <>
      <header className="topbar">
        <div className="wrap">
          <h1>AI Document Intelligence</h1>
          <p>Extract, validate and search invoices from PDFs, scans, images and spreadsheets</p>
        </div>
      </header>
      <main className="wrap main">
        <div className="stats">
          <div className="stat"><b>{docs.length}</b><span>Documents</span></div>
          <div className="stat ok"><b>{c.done || 0}</b><span>Done</span></div>
          <div className="stat warn"><b>{c.needs_review || 0}</b><span>Needs review</span></div>
          <div className="stat err"><b>{c.failed || 0}</b><span>Failed</span></div>
          <div className="stat info"><b>{inflight}</b><span>In progress</span></div>
        </div>

        {msg && <div className={"toast" + (msg.err ? " err" : "")} onClick={() => setMsg(null)}><span>{msg.text}</span><span>✕</span></div>}

        <section className="card">
          <div className={"drop" + (over ? " over" : "")}
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setOver(true); }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
            <div className="big">{busy ? "Uploading…" : "Drop files here or click to browse"}</div>
            <small>PDF · JPG · PNG · TIFF · XLSX · XLS · CSV — multiple files supported</small>
            <input ref={fileRef} type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv"
              onChange={(e) => upload(e.target.files)} />
          </div>
          {docs.length > 0 && (
            <>
              <div className="progress"><div style={{ width: `${(finished / docs.length) * 100}%` }} /></div>
              <small className="muted">{finished} of {docs.length} processed</small>
            </>
          )}
        </section>

        <section className="card">
          <form onSubmit={doSearch} className="row">
            <input className="grow" value={searchQ} onChange={(e) => setSearchQ(e.target.value)}
              placeholder="🔍  Search by supplier, invoice number, or any text…" />
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="hybrid">Hybrid</option><option value="keyword">Keyword</option><option value="semantic">Semantic</option>
            </select>
            <button className="primary">Search</button>
            {results && <button type="button" onClick={() => { setResults(null); setSearchQ(""); }}>Clear</button>}
          </form>
          {results && (
            <ul className="results">{results.length === 0 && <li className="muted">No results</li>}
              {results.map((r) => (
                <li key={r.id}><a href="#" onClick={(e) => { e.preventDefault(); open(r.id); }}>{r.filename}</a>{" "}
                  <Pill s={r.status} /> <small className="muted">score {r.score}</small></li>
              ))}
            </ul>
          )}
        </section>

        <div className={"layout" + (selected ? " split" : "")}>
          <section className="card">
            <div className="row" style={{ marginBottom: 12 }}>
              <h2 className="grow" style={{ margin: 0 }}>Documents</h2>
              <select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}>
                <option value="">All statuses</option>
                {Object.keys(COLORS).map((s) => <option key={s} value={s}>{LABEL[s] || s}</option>)}
              </select>
              <input placeholder="Filter text" value={filter.q} onChange={(e) => setFilter({ ...filter, q: e.target.value })} />
              <button onClick={async () => { const r = await api.reprocessFailed(); setMsg({ text: `${r.requeued.length} failed job(s) requeued` }); refresh(); }}>
                ↻ Retry failed
              </button>
            </div>
            <table>
              <thead><tr><th>File</th><th>Status</th><th>Pages</th><th>Time</th></tr></thead>
              <tbody>
                {docs.map((d) => (
                  <tr key={d.id} onClick={() => open(d.id)} className={selected?.id === d.id ? "sel" : ""}>
                    <td className="name" title={d.filename}>{d.filename}</td>
                    <td><Pill s={d.status} /></td>
                    <td>{d.page_count || "–"}</td>
                    <td className="muted">{d.processing_ms != null ? `${d.processing_ms} ms` : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {docs.length === 0 && <div className="empty">No documents yet. Upload some above to get started.</div>}
          </section>
          {selected && <Detail doc={selected} onClose={() => setSelected(null)} onChange={() => { open(selected.id); refresh(); }} />}
        </div>
      </main>
    </>
  );
}

function Detail({ doc, onClose, onChange }) {
  return (
    <section className="card">
      <div className="row">
        <h2 className="grow" style={{ margin: 0, wordBreak: "break-all" }}>{doc.filename}</h2>
        <button onClick={onClose}>✕</button>
      </div>
      <p><Pill s={doc.status} /> {doc.method && <small className="muted">&nbsp;via {doc.method} · {doc.page_count} page(s)</small>}</p>
      {doc.error && (
        <div className="toast err" style={{ cursor: "default" }}>
          <span>{doc.error}</span>
          <button onClick={async () => { await api.reprocess(doc.id); onChange(); }}>Reprocess</button>
        </div>
      )}
      {doc.invoices.map((inv) => <InvoiceForm key={inv.id + "-" + inv.corrected + "-" + inv.validation_errors.length} inv={inv} onSaved={onChange} />)}
      <details style={{ marginTop: 14 }}><summary className="muted">Processing history</summary>
        <ul>{doc.history.map((h, i) => <li key={i}><small className="muted">{h.at.replace("T", " ").slice(0, 19)} — <b>{h.event}</b> {h.detail}</small></li>)}</ul>
      </details>
    </section>
  );
}

function InvoiceForm({ inv, onSaved }) {
  const [v, setV] = useState(() => Object.fromEntries(FIELDS.map((f) => [f, inv[f] ?? ""])));
  const [items, setItems] = useState(inv.line_items);
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    const body = Object.fromEntries(FIELDS.map((f) => [f, v[f] === "" ? null : NUMERIC.has(f) ? Number(v[f]) : v[f]]));
    body.line_items = items;
    await api.correct(inv.id, body);
    setSaving(false);
    onSaved();
  };
  const bad = (f) => inv.validation_errors.some((e) => e.field === f);
  return (
    <div className="inv">
      <div className="row" style={{ marginBottom: 10 }}>
        <small className="muted">Confidence <b>{Math.round((inv.confidence || 0) * 100)}%</b></small>
        {inv.corrected && <span className="pill" style={{ background: "#0ea5e9" }}>corrected</span>}
        {inv.needs_review && <span className="pill" style={{ background: "#d97706" }}>needs review</span>}
      </div>
      <div className="grid2">
        {FIELDS.map((f) => (
          <label key={f} className="f">{f.replace("_", " ")}
            <input className={bad(f) ? "bad" : ""} value={v[f]} placeholder="(not found)"
              onChange={(e) => setV({ ...v, [f]: e.target.value })} />
          </label>
        ))}
      </div>
      {items.length > 0 && (
        <table className="items" style={{ marginTop: 14 }}>
          <thead><tr><th>Description</th><th>Qty</th><th>Unit price</th><th>Amount</th></tr></thead>
          <tbody>{items.map((it, i) => (
            <tr key={i} style={{ cursor: "default" }}>{["description", "quantity", "unit_price", "amount"].map((k) => (
              <td key={k}><input value={it[k] ?? ""}
                onChange={(e) => setItems(items.map((x, j) => j === i ? { ...x, [k]: k === "description" ? e.target.value : e.target.value === "" ? null : Number(e.target.value) } : x))} /></td>
            ))}</tr>
          ))}</tbody>
        </table>
      )}
      {inv.validation_errors.length > 0 && (
        <ul className="issues">{inv.validation_errors.map((e, i) => (
          <li key={i} className={e.severity}><b>{e.code.replace(/_/g, " ")}</b> — {e.message}</li>
        ))}</ul>
      )}
      <button className="primary" onClick={save} disabled={saving}>{saving ? "Saving…" : "Save corrections"}</button>
    </div>
  );
}
