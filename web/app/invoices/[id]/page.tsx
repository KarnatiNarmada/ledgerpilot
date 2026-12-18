import { Suspense } from "react";
import { Loading } from "@/components/Notice";
import { InvoiceView } from "./InvoiceView";

// The invoice id comes from the URL, so the view renders inside Suspense
// (Next.js 16 prerenders the page shell and fills in the invoice in the browser).
export default function InvoicePage() {
  return (
    <Suspense fallback={<Loading />}>
      <InvoiceView />
    </Suspense>
  );
}
