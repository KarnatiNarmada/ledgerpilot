"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNotice, Loading } from "@/components/Notice";
import { StatusBadge } from "@/components/StatusBadge";
import { api, money, type InvoiceSummary, type Status } from "@/lib/api";

const tabs: { status?: Status; title: string }[] = [
  { status: "needs_review", title: "Needs review" },
  { status: "ready", title: "Ready to post" },
  { status: "posted", title: "Posted" },
  { status: "rejected", title: "Rejected" },
  { title: "All" },
];

export default function QueuePage() {
  const [tab, setTab] = useState(0);
  const [rows, setRows] = useState<InvoiceSummary[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setRows(null);
    setError("");
    api.invoices(tabs[tab].status).then(setRows).catch((e) => setError(e.message));
  }, [tab]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Review queue</h1>
        <p className="text-sm text-slate-500">Nothing is posted until a person approves it.</p>
      </div>

      <div className="flex gap-1 border-b border-slate-200">
        {tabs.map((t, i) => (
          <button
            key={t.title}
            onClick={() => setTab(i)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm ${i === tab ? "border-slate-900 font-medium text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800"}`}
          >
            {t.title}
          </button>
        ))}
      </div>

      {error && <ErrorNotice message={error} />}
      {!rows && !error && <Loading />}
      {rows && rows.length === 0 && <p className="text-sm text-slate-500">Nothing here.</p>}
      {rows && rows.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Invoice</th>
                <th className="px-4 py-3">Vendor</th>
                <th className="px-4 py-3">PO</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Open issues</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.invoice_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <Link href={`/invoices/${r.invoice_id}`} className="font-medium text-slate-900 hover:underline">
                      {r.invoice_number}
                    </Link>
                    <span className="ml-2 text-xs text-slate-400">#{r.invoice_id}</span>
                  </td>
                  <td className="px-4 py-3">{r.vendor ?? <span className="text-rose-600">Not in vendor master</span>}</td>
                  <td className="px-4 py-3 font-mono text-xs">{r.po_number ?? "-"}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{money(r.total)}</td>
                  <td className="px-4 py-3"><StatusBadge status={r.status} /></td>
                  <td className="px-4 py-3 text-right tabular-nums">{r.open_exceptions || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
