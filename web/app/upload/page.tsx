"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNotice } from "@/components/Notice";
import { StatusBadge } from "@/components/StatusBadge";
import { api, label, type UploadResult } from "@/lib/api";

export default function UploadPage() {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<UploadResult | null>(null);
  const [quota, setQuota] = useState<{ used: number; limit: number | null } | null>(null);

  useEffect(() => {
    api.dashboard().then((d) => setQuota({ used: d.uploads_today, limit: d.daily_upload_limit })).catch(() => {});
  }, [result]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api.upload(file));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Upload an invoice</h1>
        <p className="text-sm text-slate-500">Claude reads the PDF, the rules check it against the ledger, and the agent explains anything it flags.</p>
      </div>

      <form onSubmit={submit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="block w-full text-sm file:mr-4 file:rounded-lg file:border-0 file:bg-slate-100 file:px-4 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200" />
        <button disabled={!file || busy} className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-40">
          {busy ? "Reading and reviewing… (about 5-10 seconds)" : "Upload and review"}
        </button>
      </form>

      {quota?.limit && (
        <p className="text-xs text-slate-500">Public demo: {Math.max(0, quota.limit - quota.used)} of {quota.limit} uploads left today.</p>
      )}

      {error && <ErrorNotice message={error} />}

      {result && (
        <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-3">
            <h2 className="font-medium">Result</h2>
            <StatusBadge status={result.status} />
          </div>
          {result.summary && <p className="text-sm text-slate-700">{result.summary}</p>}
          {result.rule_findings.length > 0 && (
            <ul className="space-y-1 text-sm">
              {result.rule_findings.map((f, i) => (
                <li key={i} className="rounded bg-amber-50 px-3 py-1.5 text-amber-900"><b>{label(f.type)}:</b> {f.reason}</li>
              ))}
            </ul>
          )}
          <p className="text-xs text-slate-400">Agent tools used: {result.tool_calls.join(", ") || "none"}</p>
          <Link href={`/invoices/${result.invoice_id}`} className="inline-block text-sm font-medium text-sky-700 hover:underline">
            Open invoice #{result.invoice_id} →
          </Link>
        </div>
      )}
    </div>
  );
}
