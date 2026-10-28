import { CircleCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, displayDate, rupees, todayIso } from "../bills/calc";
import { useOutstanding, useReceived, useRecordPayment, type OpenBill } from "./api";
import { PaymentBadge } from "./PaymentBadge";

function badgeFor(b: OpenBill) {
  return {
    status: "issued" as const,
    payment_status: apiPaise(b.paid) > 0 ? ("part_paid" as const) : ("unpaid" as const),
    due_now: b.due_now,
    overdue_days: b.overdue_days,
  };
}

function MarkPaidButton({ bill }: { bill: OpenBill }) {
  const record = useRecordPayment();
  return (
    <span className="inline-flex flex-col items-end gap-1">
      <Button
        type="button"
        variant="secondary"
        className="px-3 py-1.5 text-sm"
        loading={record.isPending}
        onClick={() =>
          record.mutate({
            billId: bill.id,
            paid_on: todayIso(),
            amount: bill.balance,
            mode: "Bank transfer",
            reference: "",
            notes: "",
          })
        }
        title="Records the full balance as received today (bank transfer)"
      >
        <CircleCheck className="size-4" aria-hidden /> Paid today
      </Button>
      {record.isError && <span className="text-xs text-red-600">{errorMessage(record.error)}</span>}
    </span>
  );
}

function ToCollect() {
  const outstanding = useOutstanding();
  if (outstanding.isPending) return <FullPageSpinner />;
  if (outstanding.isError) return <Alert tone="error">{errorMessage(outstanding.error)}</Alert>;
  const bills = outstanding.data;
  if (bills.length === 0) return <Alert tone="success">Every bill is paid. Nothing to collect.</Alert>;
  const total = bills.reduce((s, b) => s + apiPaise(b.balance), 0);
  const due = bills.filter((b) => b.due_now);

  return (
    <>
      <p className="mb-3 text-[15px] text-slate-700">
        {bills.length} unpaid bill{bills.length === 1 ? "" : "s"}, ₹{rupees(total)} to collect.{" "}
        {due.length > 0 && (
          <strong className="text-red-700">
            {due.length} past the 15th: ₹{rupees(due.reduce((s, b) => s + apiPaise(b.balance), 0))}.
          </strong>
        )}
      </p>
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full min-w-[640px] text-left text-[15px]">
          <thead className="bg-slate-50 text-sm text-slate-600">
            <tr>
              <th className="px-4 py-3 font-medium">Bill</th>
              <th className="px-4 py-3 font-medium">Company</th>
              <th className="px-4 py-3 font-medium">Due by</th>
              <th className="px-4 py-3 text-right font-medium">Balance (₹)</th>
              <th className="px-4 py-3 font-medium">Status</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {bills.map((b) => (
              <tr key={b.id} className={b.due_now ? "bg-red-50/40" : ""}>
                <td className="px-4 py-3">
                  <Link to={`/bills/${b.id}`} className="font-semibold hover:underline">
                    {b.number_text}
                  </Link>
                  <div className="text-sm text-slate-500">{displayDate(b.bill_date)}</div>
                </td>
                <td className="px-4 py-3">{b.company_name}</td>
                <td className="px-4 py-3">{displayDate(b.due_date)}</td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums">{rupees(apiPaise(b.balance))}</td>
                <td className="px-4 py-3">
                  <PaymentBadge bill={badgeFor(b)} />
                </td>
                <td className="px-4 py-2 text-right">
                  <MarkPaidButton bill={b} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Received() {
  const received = useReceived();
  if (received.isPending) return <FullPageSpinner />;
  if (received.isError) return <Alert tone="error">{errorMessage(received.error)}</Alert>;
  if (received.data.length === 0) return <p className="text-[15px] text-slate-600">No payments recorded yet.</p>;
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="w-full min-w-[560px] text-left text-[15px]">
        <thead className="bg-slate-50 text-sm text-slate-600">
          <tr>
            <th className="px-4 py-3 font-medium">Date</th>
            <th className="px-4 py-3 font-medium">Bill</th>
            <th className="px-4 py-3 font-medium">Company</th>
            <th className="px-4 py-3 font-medium">How</th>
            <th className="px-4 py-3 text-right font-medium">Amount (₹)</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {received.data.map((p) => (
            <tr key={p.id}>
              <td className="px-4 py-3">{displayDate(p.paid_on)}</td>
              <td className="px-4 py-3">
                <Link to={`/bills/${p.bill_id}`} className="font-semibold hover:underline">
                  {p.bill_number_text}
                </Link>
                <span className="text-sm text-slate-500"> ({p.fy})</span>
              </td>
              <td className="px-4 py-3">{p.company_name}</td>
              <td className="px-4 py-3 text-slate-700">
                {p.mode}
                {p.reference && <span className="text-sm text-slate-500"> · {p.reference}</span>}
              </td>
              <td className="px-4 py-3 text-right font-semibold tabular-nums">{rupees(apiPaise(p.amount))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PaymentsPage() {
  const [tab, setTab] = useState<"collect" | "received">("collect");
  const tabs = [
    { key: "collect", label: "To collect" },
    { key: "received", label: "Received" },
  ] as const;
  return (
    <>
      <PageHeader
        title="Payments"
        description="Bills are due on the 15th of the month after the bill date."
      />
      <div className="mb-5 flex gap-1 border-b border-slate-200" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`-mb-px border-b-2 px-3 py-2.5 text-[15px] font-medium ${
              tab === t.key ? "border-brand-700 text-brand-800" : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "collect" ? <ToCollect /> : <Received />}
    </>
  );
}
