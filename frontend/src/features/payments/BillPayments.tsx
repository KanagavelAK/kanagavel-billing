import { CircleCheck, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, ConfirmButton, SelectField, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import type { Bill } from "../bills/api";
import { apiPaise, displayDate, parsePaise, rupees, todayIso } from "../bills/calc";
import { PAYMENT_MODES, useDeletePayment, useRecordPayment, type PaymentInput } from "./api";
import { PaymentBadge } from "./PaymentBadge";

function RecordPaymentForm({ bill }: { bill: Bill }) {
  const record = useRecordPayment();
  const balance = bill.balance;
  const [values, setValues] = useState<PaymentInput>({
    paid_on: todayIso(),
    amount: balance.replace(/\.00$/, ""),
    mode: "Bank transfer",
    reference: "",
    notes: "",
  });
  const [problem, setProblem] = useState<string>();
  const set = (field: keyof PaymentInput) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [field]: e.target.value }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const paise = parsePaise(values.amount);
    if (!paise) return setProblem("Enter the amount received.");
    if (paise > apiPaise(balance)) return setProblem(`That is more than the balance (₹${rupees(apiPaise(balance))}).`);
    if (!values.paid_on) return setProblem("Choose the date it was received.");
    setProblem(undefined);
    record.mutate({ billId: bill.id, ...values, amount: values.amount.replace(/[,\s]/g, "") });
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {(problem || record.isError) && <Alert tone="error">{problem ?? errorMessage(record.error)}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <TextField label="Date received" type="date" max={todayIso()} value={values.paid_on} onChange={set("paid_on")} />
        <TextField label="Amount (₹)" inputMode="decimal" value={values.amount} onChange={set("amount")} />
        <SelectField label="How" value={values.mode} onChange={set("mode")}>
          {PAYMENT_MODES.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </SelectField>
        <TextField
          label="Reference"
          hint="Cheque no. / UTR (optional)"
          value={values.reference}
          onChange={set("reference")}
        />
      </div>
      <Button type="submit" loading={record.isPending}>
        Record payment
      </Button>
    </form>
  );
}

export function BillPayments({ bill }: { bill: Bill }) {
  const record = useRecordPayment();
  const remove = useDeletePayment();
  const cancelled = bill.status === "cancelled";
  const open = !cancelled && bill.payment_status !== "paid";

  return (
    <Card title="Payment" className="mt-6">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 text-[15px]">
          <PaymentBadge bill={bill} />
          <span>
            Total <strong className="tabular-nums">₹{rupees(apiPaise(bill.total))}</strong>
          </span>
          <span>
            Received <strong className="tabular-nums">₹{rupees(apiPaise(bill.paid))}</strong>
          </span>
          <span>
            Balance <strong className="tabular-nums">₹{rupees(apiPaise(bill.balance))}</strong>
          </span>
          {!cancelled && (
            <span className="text-slate-600">Due by {displayDate(bill.due_date)}</span>
          )}
        </div>

        {bill.payments.length > 0 && (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {bill.payments.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-[15px]">
                <span className="w-24 text-slate-600">{displayDate(p.paid_on)}</span>
                <span className="w-28 font-semibold tabular-nums">₹{rupees(apiPaise(p.amount))}</span>
                <span className="text-slate-700">{p.mode}</span>
                {p.reference && <span className="text-sm text-slate-500">Ref: {p.reference}</span>}
                <span className="ml-auto">
                  <ConfirmButton
                    small
                    label={<><Trash2 className="size-4" aria-hidden /> Remove</>}
                    question="Remove this payment?"
                    confirmLabel="Yes"
                    pending={remove.isPending}
                    onConfirm={() => remove.mutate(p.id)}
                  />
                </span>
              </li>
            ))}
          </ul>
        )}
        {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}

        {open && (
          <>
            <div className="flex flex-wrap items-center gap-3 rounded-lg bg-emerald-50 px-4 py-3">
              <span className="text-[15px] text-emerald-900">
                Received the full balance of ₹{rupees(apiPaise(bill.balance))} today?
              </span>
              <Button
                type="button"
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
              >
                <CircleCheck className="size-4" aria-hidden /> Mark fully paid today
              </Button>
              {record.isError && <span className="text-sm text-red-700">{errorMessage(record.error)}</span>}
            </div>
            <details className="group">
              <summary className="cursor-pointer text-[15px] font-medium text-brand-700 hover:underline">
                Record a part payment, or one received on another day
              </summary>
              <div className="mt-4">
                <RecordPaymentForm key={bill.balance} bill={bill} />
              </div>
            </details>
          </>
        )}
      </div>
    </Card>
  );
}
