import { BellRing, CircleCheck } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Card } from "../../components/ui";
import { useBillStats } from "../bills/api";
import { apiPaise, fyOf, rupees, todayIso } from "../bills/calc";
import { useBusiness } from "../business/api";
import { useMaterials } from "../materials/api";
import { useParties } from "../parties/api";
import { usePaymentSummary, type OpenBill } from "../payments/api";
import { PaymentBadge } from "../payments/PaymentBadge";
import { useBackups } from "../backup/api";
import { useOwed } from "../purchases/api";
import { useGstYear } from "../reports/api";

function Tile({
  label,
  value,
  note,
  to,
  alert = false,
}: {
  label: string;
  value?: string;
  note: string;
  to?: string;
  alert?: boolean;
}) {
  const body = (
    <>
      <p className="text-sm font-medium text-slate-600">{label}</p>
      <p
        className={`mt-2 text-2xl font-semibold ${
          !value ? "text-slate-300" : alert ? "text-red-700" : "text-slate-900"
        }`}
      >
        {value ?? "—"}
      </p>
      <p className="mt-1 text-xs text-slate-500">{note}</p>
    </>
  );
  const box = `block rounded-xl border bg-white p-5 shadow-sm ${alert ? "border-red-200" : "border-slate-200"}`;
  return to ? (
    <Link to={to} className={`${box} hover:border-brand-500`}>
      {body}
    </Link>
  ) : (
    <div className={box}>{body}</div>
  );
}

/** Shown from the 15th: bills from earlier months that are still unpaid. */
function PaymentReminder({ bills }: { bills: OpenBill[] }) {
  if (bills.length === 0) return null;
  return (
    <section className="mb-6 rounded-xl border border-red-200 bg-red-50 p-5">
      <h2 className="flex items-center gap-2 text-lg font-semibold text-red-900">
        <BellRing className="size-5" aria-hidden /> Payment reminder
      </h2>
      <p className="mt-1 text-[15px] text-red-900">
        These bills were due on the 15th and are not fully paid yet:
      </p>
      <ul className="mt-3 divide-y divide-red-100 rounded-lg bg-white">
        {bills.slice(0, 8).map((b) => (
          <li key={b.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5 text-[15px]">
            <Link to={`/bills/${b.id}`} className="font-semibold text-slate-900 hover:underline">
              Bill {b.number_text}
            </Link>
            <span className="flex-1 text-slate-700">{b.company_name}</span>
            <span className="font-semibold tabular-nums">₹{rupees(apiPaise(b.balance))}</span>
            <PaymentBadge
              bill={{ status: "issued", payment_status: "unpaid", due_now: b.due_now, overdue_days: b.overdue_days }}
            />
          </li>
        ))}
      </ul>
      <Link to="/payments" className="mt-3 inline-block text-[15px] font-medium text-red-900 underline">
        {bills.length > 8 ? `See all ${bills.length} in Payments` : "Go to Payments"}
      </Link>
    </section>
  );
}

export function DashboardPage() {
  const business = useBusiness();
  const companies = useParties("companies");
  const suppliers = useParties("suppliers");
  const materials = useMaterials();
  const stats = useBillStats();
  const payments = usePaymentSummary();
  const owed = useOwed();
  const backups = useBackups();
  const lastBackup = backups.data?.backups[0]?.created_at;
  const backupStale =
    backups.data !== undefined && (!lastBackup || Date.now() - new Date(lastBackup).getTime() > 3 * 86_400_000);
  const gst = useGstYear(fyOf(todayIso()));
  const gstMonth = gst.data?.months.find((m) => m.month === gst.data?.current_month);
  const yearSales = gst.data?.months.reduce((s, m) => s + apiPaise(m.sales_taxable) + apiPaise(m.sales_gst), 0);

  const steps = [
    { done: true, text: "Login and business details are set up" },
    { done: !!companies.data?.length, text: "Add the companies you bill", to: "/companies" },
    { done: !!suppliers.data?.length, text: "Add your suppliers", to: "/suppliers" },
    {
      done: !!materials.data?.length,
      text: "Add the material names (for suggestions while typing bills)",
      to: "/settings/materials",
    },
    { done: !!stats.data?.month_count, text: "Create your first sales bill", to: "/bills/new" },
  ];

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={business.data ? business.data.name : "Your business at a glance"}
      />

      <PaymentReminder bills={payments.data?.due_bills ?? []} />

      {backupStale && (
        <div className="mb-6">
          <Alert tone="error">
            {lastBackup
              ? `The last backup was on ${new Date(lastBackup).toLocaleDateString("en-IN", { dateStyle: "medium" })}. `
              : "There is no backup yet. "}
            <Link to="/settings/backups" className="font-medium underline">
              Back up now
            </Link>{" "}
            — and check the backup drive is connected.
          </Alert>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Tile
          label="This month's sales"
          value={stats.data ? `₹${rupees(apiPaise(stats.data.month_total))}` : undefined}
          note={
            stats.data
              ? `${stats.data.month_count} bill${stats.data.month_count === 1 ? "" : "s"} in ${stats.data.month_label}`
              : "Loading…"
          }
        />
        <Tile
          label="Sales this year"
          value={yearSales !== undefined ? `₹${rupees(yearSales)}` : undefined}
          note={gst.data ? `April ${gst.data.fy} onwards, GST included` : "Loading…"}
          to="/reports/customers"
        />
        <Tile
          label={gstMonth ? `GST to pay · ${gstMonth.label}` : "GST to pay"}
          value={gstMonth ? `₹${rupees(apiPaise(gstMonth.payable))}` : undefined}
          note={
            gstMonth
              ? apiPaise(gstMonth.credit_carried)
                ? `So far; ₹${rupees(apiPaise(gstMonth.credit_carried))} credit to carry`
                : "So far this month, after purchase credit"
              : "Loading…"
          }
          to="/gst"
        />
        <Tile
          label="Unpaid bills"
          value={payments.data ? `₹${rupees(apiPaise(payments.data.unpaid_total))}` : undefined}
          note={payments.data ? `${payments.data.unpaid_count} bill${payments.data.unpaid_count === 1 ? "" : "s"} to collect` : "Loading…"}
          to="/payments"
        />
        <Tile
          label="Due (past the 15th)"
          value={payments.data ? `₹${rupees(apiPaise(payments.data.due_total))}` : undefined}
          note={payments.data ? `${payments.data.due_count} bill${payments.data.due_count === 1 ? "" : "s"}` : "Loading…"}
          to="/payments"
          alert={!!payments.data?.due_count}
        />
        <Tile
          label="To pay suppliers"
          value={owed.data ? `₹${rupees(apiPaise(owed.data.total))}` : undefined}
          note={
            owed.data
              ? `${owed.data.bill_count} purchase bill${owed.data.bill_count === 1 ? "" : "s"}` +
                (owed.data.overdue_count ? ` · ${owed.data.overdue_count} overdue` : "")
              : "Loading…"
          }
          to="/purchases"
          alert={!!owed.data?.overdue_count}
        />
      </div>

      <Card title="Getting started" className="mt-6">
        <ul className="space-y-3">
          {steps.map(({ done, text, to }) => (
            <li key={text} className="flex items-start gap-3 text-[15px]">
              <CircleCheck
                className={`mt-0.5 size-5 shrink-0 ${done ? "text-emerald-600" : "text-slate-300"}`}
                aria-hidden
              />
              {to && !done ? (
                <Link to={to} className="font-medium text-brand-700 hover:underline">
                  {text}
                </Link>
              ) : (
                <span className={done ? "text-slate-900" : "text-slate-600"}>{text}</span>
              )}
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
