// Every call to the FastAPI backend goes through here.
// The backend address comes from NEXT_PUBLIC_API_URL (set in .env.local, or on Vercel later).
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Status = "received" | "ready" | "needs_review" | "posted" | "rejected";

export type InvoiceSummary = {
  invoice_id: number;
  invoice_number: string;
  vendor: string | null;
  invoice_date: string | null;
  po_number: string | null;
  total: string;
  status: Status;
  open_exceptions: number;
};

export type JournalLine = { account: string; debit: string; credit: string; posted_by?: string };

export type InvoiceDetail = InvoiceSummary & {
  has_pdf: boolean;
  agent_summary: string | null;
  lines: { description: string; quantity: string; unit_price: string; amount: string }[];
  exceptions: { type: string; reason: string; resolved_by: string | null; resolved_at: string | null }[];
  proposed_journal: JournalLine[] | null;
  cannot_post_reason: string | null;
  posted_journal: JournalLine[];
  audit_trail: { step: string; tool: string | null; latency_ms: number | null; at: string | null }[];
};

export type Dashboard = {
  invoices_by_status: Record<string, number>;
  waiting_for_review: number;
  needs_review_share: number;
  exceptions_by_type: Record<string, number>;
  agent_concerns: number;
  uploads_today: number;
  daily_upload_limit: number | null;
  amount_posted: string;
};

export type UploadResult = {
  invoice_id: number;
  status: Status;
  summary: string;
  rule_findings: { type: string; reason: string }[];
  agent_concerns: string[];
  tool_calls: string[];
};

// Sends a request and turns FastAPI's {"detail": ...} errors into a readable message.
async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new Error(`Cannot reach the API at ${API}. Is the backend running?`);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    const message = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : res.statusText;
    throw new Error(message);
  }
  return body as T;
}

export const api = {
  dashboard: () => call<Dashboard>("/dashboard"),
  invoices: (status?: Status) => call<InvoiceSummary[]>(`/invoices${status ? `?status=${status}` : ""}`),
  invoice: (id: string | number) => call<InvoiceDetail>(`/invoices/${id}`),
  approve: (id: number, approver: string, note?: string) =>
    call(`/invoices/${id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approver, note: note || null }),
    }),
  reject: (id: number, approver: string, reason: string) =>
    call(`/invoices/${id}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approver, reason }),
    }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return call<UploadResult>("/invoices", { method: "POST", body: form });
  },
};

export function money(value: string | number) {
  return Number(value).toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export function label(text: string) {
  return text.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase()).replace(/\bpo\b/g, "PO");
}
