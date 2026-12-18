"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ErrorNotice, Loading } from "@/components/Notice";
import { StatusBadge } from "@/components/StatusBadge";
import { useApprover } from "@/components/useApprover";
import { API, api, label, money, type InvoiceDetail, type JournalLine } from "@/lib/api";

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="mb-3 font-medium">{title}</h2>
      {children}
    </section>
  );
}

function Journal({ lines }: { lines: JournalLine[] }) {
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
        <tr><th className="py-1">Account</th><th className="py-1 text-right">Debit</th><th className="py-1 text-right">Credit</th></tr>
      </thead>
      <tbody>
        {lines.map((l) => (
          <tr key={l.account} className="border-t border-slate-100">
            <td className="py-1.5">{l.account}</td>
            <td className="py-1.5 text-right tabular-nums">{Number(l.debit) ? money(l.debit) : ""}</td>
            <td className="py-1.5 text-right tabular-nums">{Number(l.credit) ? money(l.credit) : ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Decision({ inv, onDone }: { inv: InvoiceDetail; onDone: () => void }) {
  const [approver, setApprover] = useApprover();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const flagged = inv.open_exceptions > 0;

  async function run(action: "approve" | "reject") {
    setBusy(true);
    setError("");
    try {
      if (action === "approve") await api.approve(inv.invoice_id, approver, note);
      else await api.reject(inv.invoice_id, approver, note);
      setNote("");
      onDone();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Your decision">
      <div className="space-y-3">
        <label className="block text-sm">
          <span className="text-slate-600">Approver</span>
          <input value={approver} onChange={(e) => setApprover(e.target.value)} placeholder="Your name"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 outline-none focus:border-slate-500" />
        </label>
        <label className="block text-sm">
          <span className="text-slate-600">
            {flagged ? "Note (required to approve a flagged invoice; also the reason if you reject)" : "Note or rejection reason"}
          </span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3}
            placeholder={flagged ? "For example: Vendor confirmed the new price by email" : ""}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 outline-none focus:border-slate-500" />
        </label>
        {error && <ErrorNotice message={error} />}
        <div className="flex gap-3">
          <button disabled={busy || !approver.trim() || !!inv.cannot_post_reason} onClick={() => run("approve")}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-40">
            Approve and post
          </button>
          <button disabled={busy || !approver.trim() || !note.trim()} onClick={() => run("reject")}
            className="rounded-lg border border-rose-300 px-4 py-2 text-sm font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-40">
            Reject
          </button>
        </div>
        <p className="text-xs text-slate-400">The server enforces every rule: duplicates can never be posted, and flagged invoices need a note.</p>
      </div>
    </Card>
  );
}

export function InvoiceView() {
  const { id } = useParams<{ id: string }>();
  const [inv, setInv] = useState<InvoiceDetail | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.invoice(id).then(setInv).catch((e) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);

  if (error) return <ErrorNotice message={error} />;
  if (!inv) return <Loading />;

  const open = inv.exceptions.filter((e) => !e.resolved_at);
  const resolved = inv.exceptions.filter((e) => e.resolved_at);
  const decidable = inv.status === "ready" || inv.status === "needs_review";

  return (
    <div className="space-y-6">
      <Link href="/queue" className="text-sm text-slate-500 hover:text-slate-800">← Review queue</Link>

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{inv.invoice_number}</h1>
            <StatusBadge status={inv.status} />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {inv.vendor ?? "Vendor not in vendor master"} · PO {inv.po_number ?? "none"} · {inv.invoice_date ?? "no date"}
          </p>
        </div>
        <div className="text-right">
          <p className="text-sm text-slate-500">Total</p>
          <p className="text-2xl font-semibold tabular-nums">{money(inv.total)}</p>
          {inv.has_pdf && (
            <a href={`${API}/invoices/${inv.invoice_id}/pdf`} target="_blank" rel="noreferrer" className="text-sm text-sky-700 hover:underline">
              Open PDF
            </a>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="space-y-6">
          {inv.agent_summary && (
            <Card title="Agent summary">
              <p className="text-sm leading-relaxed text-slate-700">{inv.agent_summary}</p>
            </Card>
          )}

          <Card title={open.length ? `Open issues (${open.length})` : "Issues"}>
            {inv.exceptions.length === 0 && <p className="text-sm text-slate-500">No problems found.</p>}
            <ul className="space-y-2">
              {open.map((e, i) => (
                <li key={`o${i}`} className="rounded-lg bg-amber-50 px-3 py-2 text-sm">
                  <span className="font-medium text-amber-900">{label(e.type)}:</span> <span className="text-amber-900">{e.reason}</span>
                </li>
              ))}
              {resolved.map((e, i) => (
                <li key={`r${i}`} className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-500">
                  <span className="font-medium">{label(e.type)}:</span> {e.reason} <span className="text-xs">(resolved by {e.resolved_by})</span>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Line items">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                <tr><th className="py-1">Description</th><th className="py-1 text-right">Qty</th><th className="py-1 text-right">Unit price</th><th className="py-1 text-right">Amount</th></tr>
              </thead>
              <tbody>
                {inv.lines.map((l, i) => (
                  <tr key={i} className="border-t border-slate-100">
                    <td className="py-1.5">{l.description}</td>
                    <td className="py-1.5 text-right tabular-nums">{Number(l.quantity)}</td>
                    <td className="py-1.5 text-right tabular-nums">{money(l.unit_price)}</td>
                    <td className="py-1.5 text-right tabular-nums">{money(l.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card title="Audit trail">
            <ol className="space-y-1 text-sm">
              {inv.audit_trail.map((a, i) => (
                <li key={i} className="flex justify-between gap-4 text-slate-600">
                  <span>{label(a.step)}{a.tool ? `: ${a.tool}` : ""}</span>
                  <span className="text-xs tabular-nums text-slate-400">{a.latency_ms != null ? `${a.latency_ms} ms` : ""}</span>
                </li>
              ))}
            </ol>
          </Card>
        </div>

        <div className="space-y-6">
          {decidable && <Decision inv={inv} onDone={load} />}
          {inv.posted_journal.length > 0 && (
            <Card title={`Posted journal entry (by ${inv.posted_journal[0].posted_by})`}>
              <Journal lines={inv.posted_journal} />
            </Card>
          )}
          {inv.proposed_journal && decidable && (
            <Card title="Journal entry if approved">
              <Journal lines={inv.proposed_journal} />
            </Card>
          )}
          {inv.cannot_post_reason && decidable && <ErrorNotice message={`Cannot post: ${inv.cannot_post_reason}`} />}
        </div>
      </div>
    </div>
  );
}
