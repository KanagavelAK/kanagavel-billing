import type { BillSummary } from "../bills/api";

const STYLES = {
  cancelled: "bg-slate-100 text-slate-600",
  paid: "bg-emerald-50 text-emerald-700",
  overdue: "bg-red-50 text-red-700",
  due: "bg-amber-50 text-amber-800",
  part_paid: "bg-amber-50 text-amber-800",
  unpaid: "bg-slate-100 text-slate-700",
};

export function paymentLabel(bill: Pick<BillSummary, "status" | "payment_status" | "due_now" | "overdue_days">) {
  if (bill.status === "cancelled") return { key: "cancelled", text: "Cancelled" } as const;
  if (bill.payment_status === "paid") return { key: "paid", text: "Paid" } as const;
  if (bill.overdue_days > 0)
    return { key: "overdue", text: `Overdue ${bill.overdue_days} day${bill.overdue_days === 1 ? "" : "s"}` } as const;
  if (bill.due_now) return { key: "due", text: "Due today" } as const;
  if (bill.payment_status === "part_paid") return { key: "part_paid", text: "Part paid" } as const;
  return { key: "unpaid", text: "Unpaid" } as const;
}

export function PaymentBadge({ bill }: { bill: Parameters<typeof paymentLabel>[0] }) {
  const { key, text } = paymentLabel(bill);
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${STYLES[key]}`}>
      {text}
    </span>
  );
}
