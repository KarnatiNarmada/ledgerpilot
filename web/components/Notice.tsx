export function ErrorNotice({ message }: { message: string }) {
  return <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{message}</div>;
}

export function Loading() {
  return <p className="text-sm text-slate-500">Loading…</p>;
}
