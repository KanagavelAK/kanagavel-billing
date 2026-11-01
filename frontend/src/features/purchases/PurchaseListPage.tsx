import { FolderInput, IndianRupee, Paperclip, Plus, Search } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { OrderSwitch, useOrder } from "../../components/SortOrder";
import { Alert, buttonClasses, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, displayDate, fyLabel, fyOf, rupees, todayIso } from "../bills/calc";
import { useOwed, usePurchases, usePurchaseYears, type PurchaseSummary } from "./api";
import { GstOnlySection } from "./GstOnly";
import { PurchaseBadge } from "./PurchaseBadge";

const gstOf = (b: PurchaseSummary) => apiPaise(b.cgst) + apiPaise(b.sgst) + apiPaise(b.igst);

/** Money still to pay, per supplier (all years). */
function Owed() {
  const owed = useOwed();
  if (!owed.data || owed.data.bill_count === 0) return null;
  const { suppliers, total, bill_count, overdue_count } = owed.data;
  return (
    <section className="mb-6 rounded-xl border border-amber-200 bg-amber-50/60 p-4 sm:p-5">
      <h2 className="text-[15px] text-amber-900">
        Still to pay suppliers: <strong className="text-lg tabular-nums">₹{rupees(apiPaise(total))}</strong>{" "}
        <span className="text-sm">
          ({bill_count} bill{bill_count === 1 ? "" : "s"}
          {overdue_count > 0 && <span className="font-semibold text-red-700">, {overdue_count} overdue</span>})
        </span>
      </h2>
      <ul className="mt-3 flex flex-wrap gap-2">
        {suppliers.map((s) => (
          <li
            key={s.supplier_id}
            className={`rounded-lg bg-white px-3 py-1.5 text-sm ring-1 ${s.overdue ? "ring-red-300" : "ring-amber-200"}`}
          >
            {s.supplier_name} <strong className="tabular-nums">₹{rupees(apiPaise(s.balance))}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PurchaseListPage() {
  const navigate = useNavigate();
  const message = (useLocation().state as { message?: string } | null)?.message;
  const years = usePurchaseYears();
  const [chosenFy, setChosenFy] = useState<number>();
  const fy = chosenFy ?? fyOf(todayIso()); // this year, even when a later year has bills dated ahead
  const bills = usePurchases(fy);
  const [search, setSearch] = useState("");
  const [addingGst, setAddingGst] = useState(false);
  const { order, setOrder, arrange } = useOrder("purchases");

  const all = bills.data ?? [];
  const term = search.trim().toLowerCase();
  const shown = arrange(
    term
      ? all.filter((b) =>
          [b.bill_number, b.supplier_name, b.description].some((text) => text.toLowerCase().includes(term)),
        )
      : all,
  );
  const sum = shown.reduce((s, b) => s + apiPaise(b.total), 0);
  const gst = shown.reduce((s, b) => s + gstOf(b), 0);

  return (
    <>
      <PageHeader
        title="Purchase bills"
        description="Bills from your suppliers. Their GST is what you can claim back as input credit."
        action={
          <div className="flex flex-wrap gap-2">
            <Link to="/purchases/old" className={buttonClasses("secondary")}>
              <FolderInput className="size-4" aria-hidden /> Upload old bills
            </Link>
            <button type="button" onClick={() => setAddingGst(true)} className={buttonClasses("secondary")}>
              <IndianRupee className="size-4" aria-hidden /> Enter GST only
            </button>
            <Link to="/purchases/new" className={buttonClasses("primary")}>
              <Plus className="size-4" aria-hidden /> New purchase bill
            </Link>
          </div>
        }
      />
      {message && (
        <div className="mb-4">
          <Alert tone="success">{message}</Alert>
        </div>
      )}
      <Owed />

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
            placeholder="Search by bill no., supplier or item"
            aria-label="Search purchase bills"
            className="block w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-10 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40"
          />
        </div>
        <OrderSwitch order={order} onChange={setOrder} />
      </div>

      <GstOnlySection fy={fy} adding={addingGst} onAddingChange={setAddingGst} />

      {years.isPending || bills.isPending ? (
        <FullPageSpinner />
      ) : bills.isError ? (
        <Alert tone="error">{errorMessage(bills.error)}</Alert>
      ) : all.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <p className="text-[15px] text-slate-600">No purchase bills in this year yet.</p>
          <Link to="/purchases/new" className={buttonClasses("primary", "mt-4")}>
            <Plus className="size-4" aria-hidden /> New purchase bill
          </Link>
        </div>
      ) : (
        <>
          <p className="mb-2 text-sm text-slate-600">
            {shown.length} bill{shown.length === 1 ? "" : "s"} · total{" "}
            <strong className="text-slate-900">₹{rupees(sum)}</strong> · GST paid{" "}
            <strong className="text-slate-900">₹{rupees(gst)}</strong>
          </p>

          <div className="hidden overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
            <table className="w-full text-left text-[15px]">
              <thead className="bg-slate-50 text-sm text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Date</th>
                  <th className="px-4 py-3 font-medium">Supplier</th>
                  <th className="px-4 py-3 font-medium">Bill no.</th>
                  <th className="px-4 py-3 text-right font-medium">GST (₹)</th>
                  <th className="px-4 py-3 text-right font-medium">Total (₹)</th>
                  <th className="px-4 py-3 font-medium">Payment</th>
                  <th className="px-2 py-3">
                    <span className="sr-only">Scan</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((b) => (
                  <tr key={b.id} onClick={() => navigate(`/purchases/${b.id}`)} className="cursor-pointer hover:bg-brand-50/60">
                    <td className="px-4 py-3">{displayDate(b.bill_date)}</td>
                    <td className="px-4 py-3">{b.supplier_name}</td>
                    <td className="px-4 py-3 font-semibold">
                      <Link to={`/purchases/${b.id}`} onClick={(e) => e.stopPropagation()} className="hover:underline">
                        {b.bill_number}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{rupees(gstOf(b))}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{rupees(apiPaise(b.total))}</td>
                    <td className="px-4 py-3">
                      <PurchaseBadge bill={b} />
                    </td>
                    <td className="px-2 py-3 text-slate-400">
                      {b.has_scan && <Paperclip className="size-4" aria-label="Scanned copy attached" />}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="space-y-3 sm:hidden">
            {shown.map((b) => (
              <li key={b.id}>
                <Link to={`/purchases/${b.id}`} className="block rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-semibold text-slate-900">{b.supplier_name}</span>
                    <span className="font-semibold tabular-nums">₹{rupees(apiPaise(b.total))}</span>
                  </div>
                  <p className="text-sm text-slate-600">
                    {displayDate(b.bill_date)} · Bill {b.bill_number}
                  </p>
                  <div className="mt-1.5">
                    <PurchaseBadge bill={b} />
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
