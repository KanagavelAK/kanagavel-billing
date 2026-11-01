import { Download, FolderInput, Plus, Search } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { OrderSwitch, useOrder } from "../../components/SortOrder";
import { Alert, buttonClasses, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { PaymentBadge } from "../payments/PaymentBadge";
import { excelUrl, useBills, useBillYears, useNumbering } from "./api";
import { apiPaise, displayDate, fyLabel, fyOf, rupees, todayIso } from "./calc";

export function BillListPage() {
  const navigate = useNavigate();
  const message = (useLocation().state as { message?: string } | null)?.message;
  const years = useBillYears();
  const [chosenFy, setChosenFy] = useState<number>();
  const fy = chosenFy ?? fyOf(todayIso()); // this year, even when a later year has bills dated ahead
  const bills = useBills(fy);
  const numbering = useNumbering(fy, fy !== undefined);
  const [search, setSearch] = useState("");
  const { order, setOrder, arrange } = useOrder("bills");

  const all = bills.data ?? [];
  const term = search.trim().toLowerCase();
  const shown = arrange(
    term ? all.filter((b) => b.number_text.includes(term) || b.company_name.toLowerCase().includes(term)) : all,
  );
  const issued = shown.filter((b) => b.status === "issued");
  const sum = issued.reduce((s, b) => s + apiPaise(b.total), 0);

  return (
    <>
      <PageHeader
        title="Sales bills"
        description="Every bill is also saved as an Excel file in the year and company folder."
        action={
          <div className="flex flex-wrap gap-2">
            <Link to="/bills/import" className={buttonClasses("secondary")}>
              <FolderInput className="size-4" aria-hidden /> Import old bills
            </Link>
            <Link to="/bills/new" className={buttonClasses("primary")}>
              <Plus className="size-4" aria-hidden /> New bill
            </Link>
          </div>
        }
      />
      {message && (
        <div className="mb-4">
          <Alert tone="success">{message}</Alert>
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-slate-700">
          <span className="mb-1.5 block">Year</span>
          <select
            value={fy ?? ""}
            onChange={(e) => setChosenFy(Number(e.target.value))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-[15px] shadow-sm"
          >
            {(years.data ?? []).map((y) => (
              <option key={y} value={y}>
                {fyLabel(y)}
              </option>
            ))}
          </select>
        </label>
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute top-3 left-3 size-4.5 text-slate-400" aria-hidden />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by bill no. or company"
            aria-label="Search bills"
            className="block w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-10 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40"
          />
        </div>
        <OrderSwitch order={order} onChange={setOrder} />
      </div>

      {years.isPending || bills.isPending ? (
        <FullPageSpinner />
      ) : bills.isError ? (
        <Alert tone="error">{errorMessage(bills.error)}</Alert>
      ) : all.length === 0 ? (
        <div className="space-y-4">
          {numbering.data && numbering.data.last_used === null && (
            <Alert tone="info">
              The first bill of {fyLabel(fy!)} will be number{" "}
              <strong>{String(numbering.data.next_number).padStart(3, "0")}</strong>. If you already
              made bills this year in Excel, set where to continue from in{" "}
              <Link to="/settings" className="font-medium underline">
                Settings → Business
              </Link>
              .
            </Alert>
          )}
          <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
            <p className="text-[15px] text-slate-600">No bills in this year yet.</p>
            <Link to="/bills/new" className={buttonClasses("primary", "mt-4")}>
              <Plus className="size-4" aria-hidden /> New bill
            </Link>
          </div>
        </div>
      ) : (
        <>
          <p className="mb-2 text-sm text-slate-600">
            {issued.length} bill{issued.length === 1 ? "" : "s"} · total{" "}
            <strong className="text-slate-900">₹{rupees(sum)}</strong>
            {shown.length !== issued.length && " (cancelled bills not counted)"}
          </p>

          <div className="hidden overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
            <table className="w-full text-left text-[15px]">
              <thead className="bg-slate-50 text-sm text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Bill no.</th>
                  <th className="px-4 py-3 font-medium">Date</th>
                  <th className="px-4 py-3 font-medium">Company</th>
                  <th className="px-4 py-3 text-right font-medium">Total (₹)</th>
                  <th className="px-4 py-3 font-medium">Payment</th>
                  <th className="px-4 py-3 font-medium">
                    <span className="sr-only">Excel</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((b) => (
                  <tr
                    key={b.id}
                    onClick={() => navigate(`/bills/${b.id}`)}
                    className={`cursor-pointer hover:bg-brand-50/60 ${b.status === "cancelled" ? "text-slate-400" : ""}`}
                  >
                    <td className="px-4 py-3 font-semibold">
                      <Link to={`/bills/${b.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">
                        {b.number_text}
                      </Link>
                    </td>
                    <td className="px-4 py-3">{displayDate(b.bill_date)}</td>
                    <td className="px-4 py-3">{b.company_name}</td>
                    <td className={`px-4 py-3 text-right tabular-nums ${b.status === "cancelled" ? "line-through" : ""}`}>
                      {rupees(apiPaise(b.total))}
                    </td>
                    <td className="px-4 py-3">
                      <PaymentBadge bill={b} />
                    </td>
                    <td className="px-4 py-2 text-right">
                      <a
                        href={excelUrl(b.id)}
                        download
                        onClick={(e) => e.stopPropagation()}
                        className="inline-flex items-center gap-1 rounded-md px-2 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-50"
                        title="Download Excel"
                      >
                        <Download className="size-4" aria-hidden /> Excel
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="space-y-3 sm:hidden">
            {shown.map((b) => (
              <li key={b.id}>
                <Link to={`/bills/${b.id}`} className="block rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-semibold text-slate-900">
                      {b.number_text}
                    </span>
                    <span className="font-semibold tabular-nums">₹{rupees(apiPaise(b.total))}</span>
                  </div>
                  <p className="text-sm text-slate-600">
                    {displayDate(b.bill_date)} · {b.company_name}
                  </p>
                  <div className="mt-1.5">
                    <PaymentBadge bill={b} />
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          {shown.length === 0 && <p className="text-[15px] text-slate-600">Nothing matches “{search}”.</p>}
        </>
      )}
    </>
  );
}
