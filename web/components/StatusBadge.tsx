import { label, type Status } from "@/lib/api";

const styles: Record<Status, string> = {
  received: "bg-slate-100 text-slate-700",
  ready: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  needs_review: "bg-amber-50 text-amber-800 ring-amber-600/20",
  posted: "bg-sky-50 text-sky-700 ring-sky-600/20",
  rejected: "bg-rose-50 text-rose-700 ring-rose-600/20",
};

export function StatusBadge({ status }: { status: Status }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ring-slate-200 ${styles[status]}`}>
      {label(status)}
    </span>
  );
}
