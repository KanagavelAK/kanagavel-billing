import { useState } from "react";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Card, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, fyLabel, fyOf, rupees, todayIso } from "../bills/calc";
import { useGstYear, useReportYears, type GstMonth } from "./api";
import { GstBars } from "./charts";

const money = (text: string) => rupees(apiPaise(text));

function Headline({ label, value, note, strong = false }: { label: string; value: string; note: string; strong?: boolean }) {
  return (
    <div className={`rounded-xl border bg-white p-5 shadow-sm ${strong ? "border-brand-200" : "border-slate-200"}`}>
      <p className="text-sm font-medium text-slate-600">{label}</p>
      <p className={`mt-2 text-2xl font-semibold tabular-nums ${strong ? "text-brand-800" : "text-slate-900"}`}>₹{value}</p>
      <p className="mt-1 text-xs text-slate-500">{note}</p>
    </div>
  );
}

/** Months up to today, and on to the last month with a bill dated ahead. */
function monthsToShow(months: GstMonth[]) {
  const last = months.findLastIndex(
    (m) => !m.future || apiPaise(m.sales_gst) !== 0 || apiPaise(m.purchase_gst) !== 0 || apiPaise(m.sales_taxable) !== 0,
  );
  return months.slice(0, last + 1);
}

function MonthTable({ months, current }: { months: GstMonth[]; current: string }) {
  const shown = monthsToShow(months);
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="w-full min-w-[720px] text-right text-[15px] tabular-nums">
        <thead className="bg-slate-50 text-sm text-slate-600">
          <tr>
            <th className="px-4 py-3 text-left font-medium">Month</th>
            <th className="px-3 py-3 font-medium">Sales (before GST)</th>
            <th className="px-3 py-3 font-medium">GST collected</th>
            <th className="px-3 py-3 font-medium">GST on purchases</th>
            <th className="px-3 py-3 font-medium">Credit from earlier</th>
            <th className="px-4 py-3 font-medium">GST to pay</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {shown.map((m) => {
            const collected = `CGST ${money(m.sales_cgst)} · SGST ${money(m.sales_sgst)} · IGST ${money(m.sales_igst)}`;
            const paid = `CGST ${money(m.purchase_cgst)} · SGST ${money(m.purchase_sgst)} · IGST ${money(m.purchase_igst)} · GST only ${money(m.purchase_gst_only)}`;
            return (
              <tr key={m.month} className={m.month === current ? "bg-brand-50/50" : ""}>
                <td className="px-4 py-3 text-left font-medium text-slate-900">
                  {m.label}
                  {m.month === current && <span className="ml-2 text-xs font-normal text-slate-500">(so far)</span>}
                  {m.future && <span className="ml-2 text-xs font-normal text-slate-500">(dated ahead)</span>}
                </td>
                <td className="px-3 py-3">{money(m.sales_taxable)}</td>
                <td className="px-3 py-3" title={collected}>
                  {money(m.sales_gst)}
                </td>
                <td className="px-3 py-3" title={paid}>
                  {money(m.purchase_gst)}
                </td>
                <td className="px-3 py-3 text-slate-600">{apiPaise(m.credit_brought) ? money(m.credit_brought) : "—"}</td>
                <td className="px-4 py-3 font-semibold text-slate-900">
                  {money(m.payable)}
                  {apiPaise(m.credit_carried) > 0 && (
                    <span className="block text-xs font-normal text-emerald-700">₹{money(m.credit_carried)} credit carried</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function GstPage() {
  const today = todayIso();
  const current = fyOf(today);
  const [fy, setFy] = useState(current);
  const year = useGstYear(fy);
  const years = useReportYears().data ?? [current];

  const months = year.data?.months ?? [];
  const now = year.data?.current_month ?? today.slice(0, 7);
  const thisMonth = months.find((m) => m.month === now);
  const lastMonthKey = (() => {
    const [y, m] = now.split("-").map(Number);
    return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`;
  })();
  const lastMonth = months.find((m) => m.month === lastMonthKey);

  return (
    <>
      <PageHeader
        title="GST"
        description="Each month: GST collected on your sales bills minus GST paid on your purchase bills."
        action={
          <label className="text-sm font-medium text-slate-700">
            <span className="mb-1.5 block">Year</span>
            <select
              value={fy}
              onChange={(e) => setFy(Number(e.target.value))}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-[15px] shadow-sm"
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {fyLabel(y)}
                </option>
              ))}
            </select>
          </label>
        }
      />

      {year.isPending ? (
        <FullPageSpinner />
      ) : year.isError ? (
        <Alert tone="error">{errorMessage(year.error)}</Alert>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {lastMonth && (
              <Headline label={`GST to pay for ${lastMonth.label}`} value={money(lastMonth.payable)} note="From last month's bills" strong />
            )}
            {thisMonth && <Headline label={`${thisMonth.label} so far`} value={money(thisMonth.payable)} note="Changes as you add bills" />}
            <Headline label="GST collected this year" value={money(year.data.sales_gst)} note={fyLabel(fy)} />
            <Headline label="GST credit this year" value={money(year.data.purchase_gst)} note="Paid on purchase bills" />
          </div>

          <Card title="Month by month">
            <GstBars
              data={monthsToShow(months).map((m) => ({
                label: m.label.slice(0, 3),
                collected: apiPaise(m.sales_gst),
                credit: apiPaise(m.purchase_gst),
                payable: apiPaise(m.payable),
              }))}
            />
          </Card>

          <MonthTable months={months} current={now} />

          <Alert tone="info">
            A guide from the bills saved in this app. Credit left over in a month is carried to the next. Your
            accountant's GST return (GSTR-3B) is the final figure — it may differ, for example where CGST, SGST and
            IGST credit are set off separately.
          </Alert>
        </div>
      )}
    </>
  );
}
