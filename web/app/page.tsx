"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ErrorNotice, Loading } from "@/components/Notice";
import { api, label, money, type Dashboard } from "@/lib/api";

function Stat({ title, value, hint }: { title: string; value: string | number; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5">
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.dashboard().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  const s = data.invoices_by_status;
  const exceptions = Object.entries(data.exceptions_by_type).sort((a, b) => b[1] - a[1]);
  const maxCount = Math.max(1, ...exceptions.map(([, n]) => n));

  return (
    <div className="space-y-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-slate-500">Invoices reviewed by the agent and approved by people.</p>
        </div>
        <Link href="/queue" className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700">
          Open review queue
        </Link>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat title="Waiting for a person" value={data.waiting_for_review} hint={`${s.needs_review ?? 0} flagged, ${s.ready ?? 0} clean`} />
        <Stat title="Posted" value={s.posted ?? 0} hint={`${money(data.amount_posted)} to accounts payable`} />
        <Stat title="Rejected" value={s.rejected ?? 0} />
        <Stat title="Share needing review" value={`${Math.round(data.needs_review_share * 100)}%`} hint="of reviewed invoices still flagged" />
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="font-medium">Exceptions by type</h2>
        <p className="mb-4 text-sm text-slate-500">
          Problems recorded by the rules. The agent also wrote {data.agent_concerns} explanation
          {data.agent_concerns === 1 ? "" : "s"} for clerks, shown on each invoice.
        </p>
        {exceptions.length === 0 ? (
          <p className="text-sm text-slate-500">No exceptions yet.</p>
        ) : (
          <ul className="space-y-2">
            {exceptions.map(([type, n]) => (
              <li key={type} className="grid grid-cols-[180px_1fr_40px] items-center gap-3 text-sm">
                <span className="text-slate-700">{label(type)}</span>
                <span className="h-2 rounded-full bg-slate-100">
                  <span className="block h-2 rounded-full bg-amber-500" style={{ width: `${(n / maxCount) * 100}%` }} />
                </span>
                <span className="text-right tabular-nums text-slate-600">{n}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
