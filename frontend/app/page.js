"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

const COLORS = { queued: "#8b95a1", processing: "#2563eb", done: "#16a34a", needs_review: "#d97706", failed: "#dc2626" };
const FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency"];
const NUMERIC = new Set(["subtotal", "tax", "total"]);

const Badge = ({ s }) => (
  <span style={{ background: COLORS[s] || "#999", color: "#fff", borderRadius: 10, padding: "2px 10px", fontSize: 12 }}>{s}</span>
);
const card = { background: "#fff", borderRadius: 10, padding: 16, boxShadow: "0 1px 3px rgba(0,0,0,.08)", marginBottom: 16 };
const btn = { padding: "6px 12px", borderRadius: 6, border: "1px solid #c5ccd3", background: "#fff", cursor: "pointer" };

export default function Home() {
  const [docs, setDocs] = useState([]);
  const [filter, setFilter] = useState({ status: "", q: "" });
  const [selected, setSelected] = useState(null);
  const [searchQ, setSearchQ] = useState("");
  const [mode, setMode] = useState("hybrid");
  const [results, setResults] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef();

  const refresh = useCallback(async () => {
    try {
      const p = Object.fromEntries(Object.entries(filter).filter(([, v]) => v));
      setDocs((await api.list({ ...p, limit: 100 })).items);
    } catch (e) { setMsg(e.message); }
  }, [filter]);

  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => {  // poll while anything is in flight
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
      setMsg(bad.length ? bad.map((b) => `${b.filename}: ${b.error}`).join("; ") : `${r.documents.length} file(s) queued`);
      refresh();
    } catch (e) { setMsg(e.message); }
    setBusy(false);
    if (fileRef.current) fileRef.current.value = "";
  };

  const open = async (id) => setSelected(await api.get(id));
  const doSearch = async (e) => {
    e.preventDefault();
    setResults(searchQ ? (await api.search(searchQ, mode)).results : null);
  };
  const counts = docs.reduce((a, d) => ({ ...a, [d.status]: (a[d.status] || 0) + 1 }), {});
  const finished = docs.filter((d) => d.status !== "queued" && d.status !== "processing").length;

  return (
    <main style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <h1 style={{ marginTop: 0 }}>AI Document Intelligence</h1>
      {msg && <div style={{ ...card, background: "#eef4ff" }} onClick={() => setMsg("")}>{msg}</div>}

      <section style={card}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files); }}>
        <strong>Upload</strong> — PDF, JPG, PNG, TIFF, XLSX, XLS, CSV (drag & drop or choose multiple)
        <div style={{ marginTop: 8 }}>
          <input ref={fileRef} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv"
            onChange={(e) => upload(e.target.files)} disabled={busy} />
        </div>
        {docs.length > 0 && (
          <div style={{ marginTop: 12 }}>
            <div style={{ height: 8, background: "#e5e8ec", borderRadius: 4, overflow: "hidden" }}>
              <div style={{ width: `${(finished / docs.length) * 100}%`, height: "100%", background: "#16a34a", transition: "width .3s" }} />
            </div>
            <small>{finished}/{docs.length} processed · {Object.entries(counts).map(([k, v]) => `${k}: ${v}`).join(" · ")}</small>
          </div>
        )}
      </section>

      <section style={card}>
        <form onSubmit={doSearch} style={{ display: "flex", gap: 8 }}>
          <input value={searchQ} onChange={(e) => setSearchQ(e.target.value)} placeholder="Search processed documents…"
            style={{ flex: 1, padding: 8 }} />
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="hybrid">hybrid</option><option value="keyword">keyword</option><option value="semantic">semantic</option>
          </select>
          <button style={btn}>Search</button>
          {results && <button type="button" style={btn} onClick={() => { setResults(null); setSearchQ(""); }}>Clear</button>}
        </form>
        {results && (
          <ul>{results.length === 0 && <li>No results</li>}
            {results.map((r) => (
              <li key={r.id}><a href="#" onClick={(e) => { e.preventDefault(); open(r.id); }}>{r.filename}</a> <Badge s={r.status} /> <small>score {r.score}</small></li>
            ))}
          </ul>
        )}
      </section>

      <div style={{ display: "grid", gridTemplateColumns: selected ? "1fr 1.2fr" : "1fr", gap: 16 }}>
        <section style={card}>
          <div style={{ display: "flex", gap: 8, marginBottom: 8, alignItems: "center" }}>
            <strong style={{ flex: 1 }}>Documents ({docs.length})</strong>
            <select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}>
              <option value="">all</option>
              {Object.keys(COLORS).map((s) => <option key={s}>{s}</option>)}
            </select>
            <input placeholder="filter text" value={filter.q} onChange={(e) => setFilter({ ...filter, q: e.target.value })} />
            <button style={btn} onClick={async () => { const r = await api.reprocessFailed(); setMsg(`${r.requeued.length} failed job(s) requeued`); refresh(); }}>
              Retry failed
            </button>
          </div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead><tr style={{ textAlign: "left" }}><th>File</th><th>Status</th><th>Pages</th><th>Time</th></tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id} onClick={() => open(d.id)} style={{ cursor: "pointer", background: selected?.id === d.id ? "#eef4ff" : "" }}>
                  <td>{d.filename}</td><td><Badge s={d.status} /></td><td>{d.page_count || "-"}</td>
                  <td>{d.processing_ms != null ? `${d.processing_ms} ms` : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        {selected && <Detail doc={selected} onClose={() => setSelected(null)} onChange={() => { open(selected.id); refresh(); }} />}
      </div>
    </main>
  );
}

function Detail({ doc, onClose, onChange }) {
  return (
    <section style={card}>
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <strong>{doc.filename}</strong> <button style={btn} onClick={onClose}>×</button>
      </div>
      <p><Badge s={doc.status} /> {doc.method && <small>via {doc.method} · {doc.page_count} page(s)</small>}</p>
      {doc.error && <p style={{ color: "#dc2626" }}>Error: {doc.error} <button style={btn} onClick={async () => { await api.reprocess(doc.id); onChange(); }}>Reprocess</button></p>}
      {doc.invoices.map((inv) => <InvoiceForm key={inv.id + "-" + inv.corrected + "-" + inv.validation_errors.length} inv={inv} onSaved={onChange} />)}
      <details><summary>Processing history</summary>
        <ul>{doc.history.map((h, i) => <li key={i}><small>{h.at} — {h.event} {h.detail}</small></li>)}</ul>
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
  const errFor = (f) => inv.validation_errors.filter((e) => e.field === f);
  return (
    <div style={{ borderTop: "1px solid #e5e8ec", paddingTop: 8, marginTop: 8 }}>
      <small>confidence {inv.confidence} {inv.corrected && "· manually corrected"} {inv.needs_review && <b style={{ color: "#d97706" }}>· needs review</b>}</small>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
        {FIELDS.map((f) => (
          <label key={f} style={{ fontSize: 13 }}>
            {f.replace("_", " ")}
            <input value={v[f]} onChange={(e) => setV({ ...v, [f]: e.target.value })}
              style={{ width: "100%", padding: 6, boxSizing: "border-box", borderColor: errFor(f).length ? "#dc2626" : "#c5ccd3" }}
              placeholder="(not found)" />
          </label>
        ))}
      </div>
      {items.length > 0 && (
        <table style={{ width: "100%", fontSize: 13, marginTop: 8 }}>
          <thead><tr style={{ textAlign: "left" }}><th>Description</th><th>Qty</th><th>Unit</th><th>Amount</th></tr></thead>
          <tbody>{items.map((it, i) => (
            <tr key={i}>{["description", "quantity", "unit_price", "amount"].map((k) => (
              <td key={k}><input style={{ width: "95%" }} value={it[k] ?? ""}
                onChange={(e) => setItems(items.map((x, j) => j === i ? { ...x, [k]: k === "description" ? e.target.value : e.target.value === "" ? null : Number(e.target.value) } : x))} /></td>
            ))}</tr>
          ))}</tbody>
        </table>
      )}
      {inv.validation_errors.length > 0 && (
        <ul style={{ fontSize: 13 }}>{inv.validation_errors.map((e, i) => (
          <li key={i} style={{ color: e.severity === "error" ? "#dc2626" : "#b45309" }}>[{e.code}] {e.message}</li>
        ))}</ul>
      )}
      <button style={{ ...btn, background: "#2563eb", color: "#fff" }} onClick={save} disabled={saving}>{saving ? "Saving…" : "Save corrections"}</button>
    </div>
  );
}
