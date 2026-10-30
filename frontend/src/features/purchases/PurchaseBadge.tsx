import type { PurchaseSummary } from "./api";

const STYLES = {
  paid: "bg-emerald-50 text-emerald-700",
  overdue: "bg-red-50 text-red-700",
  part_paid: "bg-amber-50 text-amber-800",
  unpaid: "bg-slate-100 text-slate-700",
};

function label(bill: Pick<PurchaseSummary, "payment_status" | "overdue_days">) {
  if (bill.payment_status === "paid") return { key: "paid", text: "Paid" } as const;
  if (bill.overdue_days > 0)
    return { key: "overdue", text: `Overdue ${bill.overdue_days} day${bill.overdue_days === 1 ? "" : "s"}` } as const;
  if (bill.payment_status === "part_paid") return { key: "part_paid", text: "Part paid" } as const;
  return { key: "unpaid", text: "To pay" } as const;
}

export function PurchaseBadge({ bill }: { bill: Pick<PurchaseSummary, "payment_status" | "overdue_days"> }) {
  const { key, text } = label(bill);
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${STYLES[key]}`}>
      {text}
    </span>
  );
}
