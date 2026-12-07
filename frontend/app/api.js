export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const KEY = process.env.NEXT_PUBLIC_API_KEY;
const h = () => (KEY ? { "x-api-key": KEY } : {});

async function j(res) {
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.status === 204 ? null : res.json();
}
export const api = {
  upload: (files) => {
    const fd = new FormData();
    [...files].forEach((f) => fd.append("files", f));
    return fetch(`${API}/api/documents`, { method: "POST", body: fd, headers: h() }).then(j);
  },
  list: (params = {}) => fetch(`${API}/api/documents?${new URLSearchParams(params)}`, { headers: h() }).then(j),
  get: (id) => fetch(`${API}/api/documents/${id}`, { headers: h() }).then(j),
  reprocess: (id) => fetch(`${API}/api/documents/${id}/reprocess`, { method: "POST", headers: h() }).then(j),
  reprocessFailed: () => fetch(`${API}/api/documents/reprocess-failed`, { method: "POST", headers: h() }).then(j),
  correct: (id, body) =>
    fetch(`${API}/api/invoices/${id}`, { method: "PATCH", body: JSON.stringify(body), headers: { "content-type": "application/json", ...h() } }).then(j),
  search: (q, mode) => fetch(`${API}/api/search?${new URLSearchParams({ q, mode })}`, { headers: h() }).then(j),
  stats: () => fetch(`${API}/api/stats`, { headers: h() }).then(j),
};
