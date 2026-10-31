import { ArrowLeft, Camera, CircleCheck, Eye, Pencil, Trash2, Upload } from "lucide-react";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, buttonClasses, Card, ConfirmButton, FullPageSpinner, SelectField, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, displayDate, parsePaise, rupees, todayIso } from "../bills/calc";
import { PAYMENT_MODES, type PaymentInput } from "../payments/api";
import {
  scanUrl,
  useDeletePurchase,
  useDeletePurchasePayment,
  usePurchase,
  useRecordPurchasePayment,
  useRemoveScan,
  useUploadScan,
  type Purchase,
} from "./api";
import { PurchaseBadge } from "./PurchaseBadge";

const money = (text: string) => `₹${rupees(apiPaise(text))}`;

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5">
      <dt className="text-slate-600">{label}</dt>
      <dd className="text-right font-medium tabular-nums text-slate-900">{children}</dd>
    </div>
  );
}

function Details({ bill }: { bill: Purchase }) {
  const other = apiPaise(bill.other_charges.replace("-", ""));
  return (
    <Card>
      <div className="grid gap-6 md:grid-cols-2">
        <dl className="text-[15px]">
          <Row label="Supplier">
            <Link to={`/suppliers/${bill.supplier_id}`} className="hover:underline">
              {bill.supplier_name}
            </Link>
          </Row>
          {bill.supplier_gstin && <Row label="Supplier GSTIN">{bill.supplier_gstin}</Row>}
          <Row label="Bill no.">{bill.bill_number}</Row>
          <Row label="Bill date">{displayDate(bill.bill_date)}</Row>
          {bill.due_date && <Row label="Pay by">{displayDate(bill.due_date)}</Row>}
          {bill.description && <Row label="What was bought">{bill.description}</Row>}
        </dl>
        <dl className="text-[15px]">
          <Row label="Taxable value">{money(bill.taxable)}</Row>
          <Row label="GST rate">{Number(bill.gst_rate)}%</Row>
          {apiPaise(bill.cgst) + apiPaise(bill.sgst) > 0 && (
            <>
              <Row label="CGST">{money(bill.cgst)}</Row>
              <Row label="SGST">{money(bill.sgst)}</Row>
            </>
          )}
          {apiPaise(bill.igst) > 0 && <Row label="IGST">{money(bill.igst)}</Row>}
          {other !== 0 && (
            <Row label="Other charges / round off">
              {bill.other_charges.startsWith("-") ? "−" : ""}₹{rupees(other)}
            </Row>
          )}
          <div className="mt-1 flex justify-between gap-4 border-t border-slate-200 pt-2 text-lg">
            <span className="font-semibold">Total</span>
            <strong className="tabular-nums">{money(bill.total)}</strong>
          </div>
        </dl>
      </div>
      {bill.notes && <p className="mt-4 rounded-lg bg-slate-50 px-4 py-3 text-[15px] whitespace-pre-wrap text-slate-700">{bill.notes}</p>}
    </Card>
  );
}

function ScanCard({ bill }: { bill: Purchase }) {
  const upload = useUploadScan();
  const remove = useRemoveScan();
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);

  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) upload.mutate({ id: bill.id, file });
    e.target.value = "";
  };

  return (
    <Card title="Scanned copy" className="mt-6">
      <div className="space-y-3 text-[15px]">
        {upload.isError && <Alert tone="error">{errorMessage(upload.error)}</Alert>}
        {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
        {bill.scan_name ? (
          <>
            <p className="text-slate-700">
              Saved as <code className="rounded bg-slate-100 px-1.5 py-0.5 text-sm break-all">{bill.scan_location}</code>
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <a href={scanUrl(bill.id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 font-medium text-brand-700 hover:bg-brand-50">
                <Eye className="size-4" aria-hidden /> View
              </a>
              <Button type="button" variant="ghost" className="px-2 py-1.5" loading={upload.isPending} onClick={() => fileInput.current?.click()}>
                <Upload className="size-4" aria-hidden /> Replace
              </Button>
              <ConfirmButton
                small
                label={<><Trash2 className="size-4" aria-hidden /> Remove</>}
                question="Remove the scanned copy?"
                confirmLabel="Yes"
                pending={remove.isPending}
                onConfirm={() => remove.mutate(bill.id)}
              />
            </div>
          </>
        ) : (
          <div className="flex flex-wrap gap-3">
            <Button type="button" loading={upload.isPending} onClick={() => fileInput.current?.click()}>
              <Upload className="size-4" aria-hidden /> Choose the scanned file…
            </Button>
            <Button type="button" variant="secondary" onClick={() => cameraInput.current?.click()} className="sm:hidden">
              <Camera className="size-4" aria-hidden /> Take a photo
            </Button>
            <p className="w-full text-sm text-slate-500">PDF, JPG or PNG, up to 15 MB.</p>
          </div>
        )}
        <input ref={fileInput} type="file" accept=".pdf,.jpg,.jpeg,.png" className="hidden" onChange={onFile} />
        <input ref={cameraInput} type="file" accept="image/*" capture="environment" className="hidden" onChange={onFile} />
      </div>
    </Card>
  );
}

function PayForm({ bill }: { bill: Purchase }) {
  const record = useRecordPurchasePayment();
  const [values, setValues] = useState<PaymentInput>({
    paid_on: todayIso(),
    amount: bill.balance.replace(/\.00$/, ""),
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
    if (!paise) return setProblem("Enter the amount paid.");
    if (paise > apiPaise(bill.balance)) return setProblem(`That is more than the balance (${money(bill.balance)}).`);
    if (!values.paid_on) return setProblem("Choose the date it was paid.");
    setProblem(undefined);
    record.mutate({ billId: bill.id, ...values, amount: values.amount.replace(/[,\s]/g, "") });
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {(problem || record.isError) && <Alert tone="error">{problem ?? errorMessage(record.error)}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <TextField label="Date paid" type="date" max={todayIso()} value={values.paid_on} onChange={set("paid_on")} />
        <TextField label="Amount (₹)" inputMode="decimal" value={values.amount} onChange={set("amount")} />
        <SelectField label="How" value={values.mode} onChange={set("mode")}>
          {PAYMENT_MODES.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </SelectField>
        <TextField label="Reference" hint="Cheque no. / UTR (optional)" value={values.reference} onChange={set("reference")} />
      </div>
      <Button type="submit" loading={record.isPending}>
        Record payment
      </Button>
    </form>
  );
}

function Payments({ bill }: { bill: Purchase }) {
  const record = useRecordPurchasePayment();
  const remove = useDeletePurchasePayment();
  const open = bill.payment_status !== "paid";

  return (
    <Card title="Payment to the supplier" className="mt-6">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-3 text-[15px]">
          <PurchaseBadge bill={bill} />
          <span>
            Total <strong className="tabular-nums">{money(bill.total)}</strong>
          </span>
          <span>
            Paid <strong className="tabular-nums">{money(bill.paid)}</strong>
          </span>
          <span>
            Still to pay <strong className="tabular-nums">{money(bill.balance)}</strong>
          </span>
        </div>

        {bill.payments.length > 0 && (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {bill.payments.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-[15px]">
                <span className="w-24 text-slate-600">{displayDate(p.paid_on)}</span>
                <span className="w-28 font-semibold tabular-nums">{money(p.amount)}</span>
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
              <span className="text-[15px] text-emerald-900">Paid the full balance of {money(bill.balance)} today?</span>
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
            <details>
              <summary className="cursor-pointer text-[15px] font-medium text-brand-700 hover:underline">
                Record a part payment, or one made on another day
              </summary>
              <div className="mt-4">
                <PayForm key={bill.balance} bill={bill} />
              </div>
            </details>
          </>
        )}
      </div>
    </Card>
  );
}

export function PurchaseViewPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const state = useLocation().state as { message?: string; error?: string } | null;
  const bill = usePurchase(id);
  const remove = useDeletePurchase();

  if (bill.isPending) return <FullPageSpinner />;
  if (bill.isError) return <Alert tone="error">{errorMessage(bill.error)}</Alert>;
  const b = bill.data;

  return (
    <div className="mx-auto max-w-5xl">
      <Link to="/purchases" className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline">
        <ArrowLeft className="size-4" /> Purchase bills
      </Link>
      <PageHeader
        title={`Purchase bill ${b.bill_number}`}
        description={`${b.supplier_name} · ${displayDate(b.bill_date)}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Link to={`/purchases/${b.id}/edit`} className={buttonClasses("secondary")}>
              <Pencil className="size-4" aria-hidden /> Edit
            </Link>
            <ConfirmButton
              label={<><Trash2 className="size-4" aria-hidden /> Delete</>}
              question={b.payments.length ? "Delete this bill and its payments?" : "Delete this bill?"}
              confirmLabel="Delete"
              pending={remove.isPending}
              onConfirm={() =>
                remove.mutate(b.id, {
                  onSuccess: () =>
                    navigate("/purchases", { state: { message: `Purchase bill ${b.bill_number} deleted.` } }),
                })
              }
            />
          </div>
        }
      />
      <div className="mb-4 space-y-3 empty:hidden">
        {state?.message && <Alert tone="success">{state.message}</Alert>}
        {state?.error && <Alert tone="error">{state.error}</Alert>}
        {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
      </div>
      <Details bill={b} />
      <ScanCard bill={b} />
      <Payments bill={b} />
    </div>
  );
}
