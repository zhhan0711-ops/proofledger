"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const initialFilters = { priority: "", score_min: "", score_max: "", carrier: "", currency: "", refund_status: "", data_source: "", created_from: "", created_to: "" };

export default function ReviewQueue() {
  const [data, setData] = useState<any>(null);
  const [resolution, setResolution] = useState<any>(null);
  const [filters, setFilters] = useState(initialFilters);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      setError("");
      const params = new URLSearchParams();
      Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
      const queue = await fetch(`${api}/api/review-queue?${params.toString()}`);
      const unresolved = await fetch(`${api}/api/review-queue/data-resolution`);
      if (!queue.ok) throw new Error((await queue.json()).detail || "Unable to load the review queue.");
      setData(await queue.json());
      setResolution(await unresolved.json());
    } catch (cause: any) { setError(cause.message || "Unable to load the review queue."); }
  };

  useEffect(() => { load(); }, []);
  const update = (key: string, value: string) => setFilters((current) => ({ ...current, [key]: value }));

  return <main className="mx-auto max-w-7xl px-6 py-10">
    <div className="mb-5 rounded border border-amber-300 bg-amber-50 p-3 font-semibold text-amber-900">Anonymised or synthetic data only</div>
    <h1 className="text-3xl font-bold">Review Queue</h1>
    <p className="mt-2 text-slate-600">Deterministic review ordering only. It is not a refund, denial, payment, or penalty decision.</p>
    <section className="mt-6 rounded border bg-white p-4">
      <h2 className="font-semibold">Filters</h2>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label>Priority<select value={filters.priority} onChange={(e) => update("priority", e.target.value)}><option value="">All</option><option>high</option><option>medium</option><option>low</option></select></label>
        <label>Minimum score<input type="number" min="0" max="100" value={filters.score_min} onChange={(e) => update("score_min", e.target.value)} /></label>
        <label>Maximum score<input type="number" min="0" max="100" value={filters.score_max} onChange={(e) => update("score_max", e.target.value)} /></label>
        <label>Carrier<input value={filters.carrier} onChange={(e) => update("carrier", e.target.value)} /></label>
        <label>Currency<input placeholder="USD" maxLength={3} value={filters.currency} onChange={(e) => update("currency", e.target.value.toUpperCase())} /></label>
        <label>Refund status<select value={filters.refund_status} onChange={(e) => update("refund_status", e.target.value)}><option value="">All</option><option>open</option><option>under_review</option><option>resolved</option><option>withdrawn</option></select></label>
        <label>Data source<select value={filters.data_source} onChange={(e) => update("data_source", e.target.value)}><option value="">All</option><option value="anonymised_or_synthetic_import">Imported anonymised / synthetic</option></select></label>
        <label>Created from<input type="date" value={filters.created_from} onChange={(e) => update("created_from", e.target.value)} /></label>
        <label>Created to<input type="date" value={filters.created_to} onChange={(e) => update("created_to", e.target.value)} /></label>
      </div>
      <div className="mt-4 flex gap-3"><button onClick={load} className="rounded bg-indigo-700 px-4 py-2 font-semibold text-white">Apply filters</button><button onClick={() => setFilters(initialFilters)} className="rounded border px-4 py-2">Clear</button></div>
    </section>
    {error && <p className="mt-4 text-red-700">{error}</p>}
    {data ? <><p className="mt-5 text-sm text-slate-600">{data.total} active candidates</p><div className="mt-3 overflow-x-auto rounded border bg-white"><table className="min-w-full text-sm"><thead className="bg-slate-50 text-left"><tr><th className="p-3">Candidate</th><th>Order</th><th>Refund</th><th>Amount</th><th>Data source</th><th>Link status</th><th>Score</th><th>Priority</th><th>Created</th></tr></thead><tbody>{data.items.map((item: any) => <tr key={item.id} className="border-t"><td className="p-3"><Link className="text-indigo-700 underline" href={`/candidates/${item.id}`}>{item.id.slice(-10)}</Link></td><td>{item.order.reference}</td><td>{item.refund_request.reference}</td><td>{item.refund_request.amount} {item.refund_request.currency}</td><td>{item.data_source}</td><td>{item.linkage_status}</td><td>{item.score.score}/100</td><td>{item.priority}</td><td>{new Date(item.created_at).toLocaleString()}</td></tr>)}</tbody></table></div></> : <p className="mt-5">Loading…</p>}
    <h2 className="mt-10 text-2xl font-bold">Data Resolution Queue</h2>
    <p className="mt-1 text-sm text-slate-600">Ambiguous, unmatched, and conflicting links are excluded from the normal review queue.</p>
    <div className="mt-3 rounded border bg-white p-4 text-sm">{resolution?.items?.length ? resolution.items.map((item: any) => <article key={item.id} className="border-b py-3 last:border-0"><p className="font-semibold">{item.source.type} · {item.linkage_status}</p><p>Blocking reason: {item.blocking_reason}</p><p>Source batch: {item.source_batch.id} · {item.source_batch.filename || "unknown file"}</p><p>Candidate matches: {item.candidate_matches.count}{item.candidate_matches.order_references?.length ? ` (${item.candidate_matches.order_references.join(", ")})` : ""}</p><p className="mt-1 text-amber-800">Manual action: {item.recommended_manual_action}</p></article>) : "No unresolved imported records."}</div>
    <style jsx>{`label{display:flex;flex-direction:column;gap:.25rem;font-size:.875rem;font-weight:500}input,select{border:1px solid #cbd5e1;border-radius:.375rem;padding:.5rem;font-weight:400}`}</style>
  </main>;
}
