import { ArrowLeft, Download, Pencil, Search } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Card, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, displayDate, rupees } from "../bills/calc";
import { useGstEntries } from "../purchases/api";
import { usePartyAnalysis, usePartyHistory, usePurchaseRegister, useSalesRegister, type Side } from "./api";
import { MonthlyBars, SERIES } from "./charts";
import { downloadCsv } from "./csv";
import { PeriodPicker, usePeriod } from "./PeriodPicker";

const TABS = [
  { to: "/reports/sales", label: "Sales register" },
  { to: "/reports/purchases", label: "Purchase register" },
  { to: "/reports/customers", label: "Customers" },
  { to: "/reports/suppliers", label: "Suppliers" },
];

const money = (text: string) => rupees(apiPaise(text));
const plain = (text: string) => (apiPaise(text) / 100).toFixed(2); // for CSV: no grouping commas

export function ReportsLayout() {
  const { search } = useLocation(); // keep the chosen period when switching tabs
  return (
    <>
      <PageHeader title="Reports" description="Search and list bills for any period, and see who you bill and buy from most." />
      <nav className="mb-5 flex gap-1 overflow-x-auto overflow-y-hidden border-b border-slate-200" aria-label="Reports">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={{ pathname: tab.to, search }}
            className={({ isActive }) =>
              `-mb-px shrink-0 border-b-2 px-3 py-2.5 text-[15px] font-medium ${
                isActive ? "border-brand-700 text-brand-800" : "border-transparent text-slate-600 hover:text-slate-900"
              }`
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  );
}

function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <div className="relative w-full max-w-xs">
      <span className="mb-1.5 block text-sm font-medium text-slate-700">Search</span>
      <Search className="pointer-events-none absolute bottom-3 left-3 size-4.5 text-slate-400" aria-hidden />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label="Search"
        className="block w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-10 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40"
      />
    </div>
  );
}

function Toolbar({ children }: { children: ReactNode }) {
  return <div className="mb-4 flex flex-wrap items-end gap-3">{children}</div>;
}

function CsvButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2.5 text-[15px] font-medium text-brand-700 ring-1 ring-slate-300 hover:bg-brand-50"
    >
      <Download className="size-4" aria-hidden /> Download for Excel (.csv)
    </button>
  );
}

/** Phones: one card per row instead of a wide table. */
function PhoneCards({ summary, children }: { summary: ReactNode; children: ReactNode }) {
  return (
    <div className="space-y-3 sm:hidden">
      <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">{summary}</div>
      <ul className="space-y-2">{children}</ul>
    </div>
  );
}

function PhoneCard({
  to,
  title,
  amount,
  lines,
  muted = false,
}: {
  to: string;
  title: ReactNode;
  amount: string;
  lines: ReactNode[];
  muted?: boolean;
}) {
  return (
    <li>
      <Link to={to} className={`block rounded-xl border border-slate-200 bg-white p-4 shadow-sm ${muted ? "opacity-60" : ""}`}>
        <div className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 truncate font-semibold text-slate-900">{title}</span>
          <span className="shrink-0 font-semibold tabular-nums">₹{amount}</span>
        </div>
        {lines.filter(Boolean).map((line, i) => (
          <p key={i} className="mt-0.5 text-sm text-slate-600">
            {line}
          </p>
        ))}
      </Link>
    </li>
  );
}

const th = "px-3 py-3 font-medium";
const td = "px-3 py-2.5";

export function SalesRegister() {
  const navigate = useNavigate();
  const { period, label } = usePeriod();
  const rows = useSalesRegister(period);
  const [search, setSearch] = useState("");
  const term = search.trim().toLowerCase();
  const all = rows.data ?? [];
  const shown = term
    ? all.filter((r) => [r.number_text, r.company_name, r.company_gstin].some((t) => t.toLowerCase().includes(term)))
    : all;
  const counted = shown.filter((r) => !r.cancelled);
  const sum = (key: "taxable" | "cgst" | "sgst" | "igst" | "total" | "balance") =>
    counted.reduce((s, r) => s + apiPaise(r[key]), 0);

  const csv = () =>
    downloadCsv(
      `Sales register ${label}.csv`,
      ["Bill no", "Date", "Company", "GSTIN", "Taxable", "CGST", "SGST", "IGST", "Total", "Balance", "Status"],
      shown.map((r) => [
        r.number_text,
        displayDate(r.bill_date),
        r.company_name,
        r.company_gstin,
        plain(r.taxable),
        plain(r.cgst),
        plain(r.sgst),
        plain(r.igst),
        plain(r.total),
        plain(r.balance),
        r.cancelled ? "Cancelled" : "",
      ]),
    );

  return (
    <>
      <Toolbar>
        <PeriodPicker />
        <SearchBox value={search} onChange={setSearch} placeholder="Bill no., company or GSTIN" />
        {shown.length > 0 && <CsvButton onClick={csv} />}
      </Toolbar>
      {rows.isPending ? (
        <FullPageSpinner />
      ) : rows.isError ? (
        <Alert tone="error">{errorMessage(rows.error)}</Alert>
      ) : shown.length === 0 ? (
        <p className="text-[15px] text-slate-600">No sales bills in {label}{term && ` matching “${search}”`}.</p>
      ) : (
        <>
        <PhoneCards
          summary={
            <>
              {counted.length} bill{counted.length === 1 ? "" : "s"} · total <strong>₹{rupees(sum("total"))}</strong> · GST{" "}
              <strong>₹{rupees(sum("cgst") + sum("sgst") + sum("igst"))}</strong>
            </>
          }
        >
          {shown.map((r) => (
            <PhoneCard
              key={r.id}
              to={`/bills/${r.id}`}
              muted={r.cancelled}
              title={`${r.number_text} · ${r.company_name}`}
              amount={money(r.total)}
              lines={[
                `${displayDate(r.bill_date)} · taxable ₹${money(r.taxable)} · GST ₹${rupees(apiPaise(r.cgst) + apiPaise(r.sgst) + apiPaise(r.igst))}`,
                r.cancelled ? "Cancelled" : apiPaise(r.balance) ? `Balance ₹${money(r.balance)}` : "Paid",
              ]}
            />
          ))}
        </PhoneCards>
        <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
          <table className="w-full min-w-[860px] text-right text-[15px] tabular-nums">
            <thead className="bg-slate-50 text-sm text-slate-600">
              <tr>
                <th className={`${th} text-left`}>Bill no.</th>
                <th className={`${th} text-left`}>Date</th>
                <th className={`${th} text-left`}>Company</th>
                <th className={th}>Taxable</th>
                <th className={th}>CGST</th>
                <th className={th}>SGST</th>
                <th className={th}>IGST</th>
                <th className={th}>Total</th>
                <th className={th}>Balance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((r) => (
                <tr
                  key={r.id}
                  onClick={() => navigate(`/bills/${r.id}`)}
                  className={`cursor-pointer hover:bg-brand-50/60 ${r.cancelled ? "text-slate-400 line-through" : ""}`}
                >
                  <td className={`${td} text-left font-semibold`}>{r.number_text}</td>
                  <td className={`${td} text-left`}>{displayDate(r.bill_date)}</td>
                  <td className={`${td} text-left`}>{r.company_name}</td>
                  <td className={td}>{money(r.taxable)}</td>
                  <td className={td}>{money(r.cgst)}</td>
                  <td className={td}>{money(r.sgst)}</td>
                  <td className={td}>{money(r.igst)}</td>
                  <td className={`${td} font-medium`}>{money(r.total)}</td>
                  <td className={td}>{apiPaise(r.balance) ? money(r.balance) : "—"}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-slate-200 bg-slate-50 font-semibold text-slate-900">
              <tr>
                <td className={`${td} text-left`} colSpan={3}>
                  {counted.length} bill{counted.length === 1 ? "" : "s"}
                  {counted.length !== shown.length && <span className="font-normal text-slate-500"> (cancelled not counted)</span>}
                </td>
                <td className={td}>{rupees(sum("taxable"))}</td>
                <td className={td}>{rupees(sum("cgst"))}</td>
                <td className={td}>{rupees(sum("sgst"))}</td>
                <td className={td}>{rupees(sum("igst"))}</td>
                <td className={td}>{rupees(sum("total"))}</td>
                <td className={td}>{rupees(sum("balance"))}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        </>
      )}
    </>
  );
}

export function PurchaseRegister() {
  const navigate = useNavigate();
  const { period, label } = usePeriod();
  const rows = usePurchaseRegister(period);
  const [search, setSearch] = useState("");
  const term = search.trim().toLowerCase();
  const all = rows.data ?? [];
  const shown = term
    ? all.filter((r) => [r.bill_number, r.supplier_name, r.supplier_gstin].some((t) => t.toLowerCase().includes(term)))
    : all;
  const sum = (key: "taxable" | "cgst" | "sgst" | "igst" | "other_charges" | "total" | "balance") =>
    shown.reduce((s, r) => s + (key === "other_charges" ? Math.round(Number(r[key]) * 100) : apiPaise(r[key])), 0);
  const signed = (paise: number) => `${paise < 0 ? "−" : ""}${rupees(Math.abs(paise))}`;
  const gstOnly = useGstEntries(period).data ?? [];
  const gstOnlySum = gstOnly.reduce((s, e) => s + apiPaise(e.amount), 0);

  const csv = () =>
    downloadCsv(
      `Purchase register ${label}.csv`,
      ["Date", "Supplier", "GSTIN", "Bill no", "Taxable", "CGST", "SGST", "IGST", "Other", "Total", "Balance", "GST only"],
      [
        ...shown.map((r) => [
          displayDate(r.bill_date),
          r.supplier_name,
          r.supplier_gstin,
          r.bill_number,
          plain(r.taxable),
          plain(r.cgst),
          plain(r.sgst),
          plain(r.igst),
          r.other_charges,
          plain(r.total),
          plain(r.balance),
          "",
        ]),
        ...gstOnly.map((e) => [displayDate(e.entry_date), e.note, "", "", "", "", "", "", "", "", "", plain(e.amount)]),
      ],
    );

  return (
    <>
      <Toolbar>
        <PeriodPicker />
        <SearchBox value={search} onChange={setSearch} placeholder="Bill no., supplier or GSTIN" />
        {(shown.length > 0 || gstOnly.length > 0) && <CsvButton onClick={csv} />}
      </Toolbar>
      {gstOnly.length > 0 && (
        <p className="mb-3 text-sm text-slate-600">
          Also <strong className="text-slate-900">₹{rupees(gstOnlySum)}</strong> GST from {gstOnly.length} GST-only entr
          {gstOnly.length === 1 ? "y" : "ies"} in {label}, listed on the{" "}
          <Link to="/purchases" className="font-medium text-brand-700 underline">
            Purchase bills
          </Link>{" "}
          page and in the download. They count on the GST page, but aren't in this table.
        </p>
      )}
      {rows.isPending ? (
        <FullPageSpinner />
      ) : rows.isError ? (
        <Alert tone="error">{errorMessage(rows.error)}</Alert>
      ) : shown.length === 0 ? (
        <p className="text-[15px] text-slate-600">No purchase bills in {label}{term && ` matching “${search}”`}.</p>
      ) : (
        <>
        <PhoneCards
          summary={
            <>
              {shown.length} bill{shown.length === 1 ? "" : "s"} · total <strong>₹{rupees(sum("total"))}</strong> · GST{" "}
              <strong>₹{rupees(sum("cgst") + sum("sgst") + sum("igst"))}</strong>
            </>
          }
        >
          {shown.map((r) => (
            <PhoneCard
              key={r.id}
              to={`/purchases/${r.id}`}
              title={`${r.supplier_name} · ${r.bill_number}`}
              amount={money(r.total)}
              lines={[
                `${displayDate(r.bill_date)} · taxable ₹${money(r.taxable)} · GST ₹${rupees(apiPaise(r.cgst) + apiPaise(r.sgst) + apiPaise(r.igst))}`,
                apiPaise(r.balance) ? `To pay ₹${money(r.balance)}` : "Paid",
              ]}
            />
          ))}
        </PhoneCards>
        <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
          <table className="w-full min-w-[860px] text-right text-[15px] tabular-nums">
            <thead className="bg-slate-50 text-sm text-slate-600">
              <tr>
                <th className={`${th} text-left`}>Date</th>
                <th className={`${th} text-left`}>Supplier</th>
                <th className={`${th} text-left`}>Bill no.</th>
                <th className={th}>Taxable</th>
                <th className={th}>CGST</th>
                <th className={th}>SGST</th>
                <th className={th}>IGST</th>
                <th className={th}>Other</th>
                <th className={th}>Total</th>
                <th className={th}>To pay</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((r) => (
                <tr key={r.id} onClick={() => navigate(`/purchases/${r.id}`)} className="cursor-pointer hover:bg-brand-50/60">
                  <td className={`${td} text-left`}>{displayDate(r.bill_date)}</td>
                  <td className={`${td} text-left`}>{r.supplier_name}</td>
                  <td className={`${td} text-left font-semibold`}>{r.bill_number}</td>
                  <td className={td}>{money(r.taxable)}</td>
                  <td className={td}>{money(r.cgst)}</td>
                  <td className={td}>{money(r.sgst)}</td>
                  <td className={td}>{money(r.igst)}</td>
                  <td className={td}>{Number(r.other_charges) ? signed(Math.round(Number(r.other_charges) * 100)) : "—"}</td>
                  <td className={`${td} font-medium`}>{money(r.total)}</td>
                  <td className={td}>{apiPaise(r.balance) ? money(r.balance) : "—"}</td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-t-2 border-slate-200 bg-slate-50 font-semibold text-slate-900">
              <tr>
                <td className={`${td} text-left`} colSpan={3}>
                  {shown.length} bill{shown.length === 1 ? "" : "s"}
                </td>
                <td className={td}>{rupees(sum("taxable"))}</td>
                <td className={td}>{rupees(sum("cgst"))}</td>
                <td className={td}>{rupees(sum("sgst"))}</td>
                <td className={td}>{rupees(sum("igst"))}</td>
                <td className={td}>{signed(sum("other_charges"))}</td>
                <td className={td}>{rupees(sum("total"))}</td>
                <td className={td}>{rupees(sum("balance"))}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        </>
      )}
    </>
  );
}

const WORDS = {
  customers: { party: "Company", amount: "Billed", owed: "To collect", one: "customer", verb: "billing" },
  suppliers: { party: "Supplier", amount: "Bought", owed: "To pay", one: "supplier", verb: "purchases" },
};

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm font-medium text-slate-600">{label}</p>
      <p className="mt-1.5 text-xl font-semibold tabular-nums text-slate-900">{value}</p>
      {note && <p className="mt-0.5 text-xs text-slate-500">{note}</p>}
    </div>
  );
}

function days(n: number | null) {
  return n === null ? "—" : `${n} day${n === 1 ? "" : "s"}`;
}

/** Customers (or suppliers) ranked by billing in the period, with a monthly trend. */
export function PartyReport({ side }: { side: Side }) {
  const { period, label } = usePeriod();
  const { search } = useLocation();
  const result = usePartyAnalysis(side, period);
  const words = WORDS[side];

  return (
    <>
      <Toolbar>
        <PeriodPicker />
      </Toolbar>
      {result.isPending ? (
        <FullPageSpinner />
      ) : result.isError ? (
        <Alert tone="error">{errorMessage(result.error)}</Alert>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label={`${words.amount} in ${label}`} value={`₹${money(result.data.total)}`} note={`${result.data.bills} bills, GST included`} />
            <Stat label={`${words.one[0].toUpperCase()}${words.one.slice(1)}s`} value={String(result.data.parties.filter((p) => p.bills).length)} note={`with bills in ${label}`} />
            <Stat label={`${words.owed} (all bills so far)`} value={`₹${money(result.data.outstanding)}`} />
          </div>

          <Card title={`Monthly ${words.verb}`}>
            <MonthlyBars name={words.amount} data={result.data.monthly.map((m) => ({ label: m.label, value: apiPaise(m.total) }))} />
          </Card>

          {result.data.parties.length === 0 ? (
            <p className="text-[15px] text-slate-600">No bills in {label}.</p>
          ) : (
            <>
            <PhoneCards summary={<>{words.one[0].toUpperCase()}{words.one.slice(1)}s, biggest first</>}>
              {result.data.parties.map((p) => (
                <PhoneCard
                  key={p.id}
                  to={`/reports/${side}/${p.id}${search}`}
                  title={p.name}
                  amount={money(p.total)}
                  lines={[
                    `${p.bills} bill${p.bills === 1 ? "" : "s"} · ${p.share}% share · avg. ${days(p.avg_days_to_pay)} to pay`,
                    apiPaise(p.outstanding) ? `${words.owed} ₹${money(p.outstanding)}` : "",
                  ]}
                />
              ))}
            </PhoneCards>
            <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
              <table className="w-full min-w-[720px] text-right text-[15px] tabular-nums">
                <thead className="bg-slate-50 text-sm text-slate-600">
                  <tr>
                    <th className={`${th} text-left`}>{words.party}</th>
                    <th className={th}>Bills</th>
                    <th className={th}>{words.amount}</th>
                    <th className={`${th} w-40 text-left`}>Share</th>
                    <th className={th}>{words.owed}</th>
                    <th className={th} title="From the bill date to full payment, for bills paid in full">
                      Avg. days to pay
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.data.parties.map((p) => (
                    <tr key={p.id} className="hover:bg-brand-50/60">
                      <td className={`${td} text-left`}>
                        <Link to={{ pathname: `/reports/${side}/${p.id}`, search }} className="font-medium text-brand-800 hover:underline">
                          {p.name}
                        </Link>
                      </td>
                      <td className={td}>{p.bills}</td>
                      <td className={`${td} font-medium`}>{money(p.total)}</td>
                      <td className={`${td} text-left`}>
                        <span className="flex items-center gap-2">
                          <span className="h-2 flex-1 rounded-full bg-slate-100">
                            <span className="block h-2 rounded-full" style={{ width: `${p.share}%`, background: SERIES[0] }} />
                          </span>
                          <span className="w-12 text-right text-sm text-slate-700">{p.share}%</span>
                        </span>
                      </td>
                      <td className={td}>{apiPaise(p.outstanding) ? money(p.outstanding) : "—"}</td>
                      <td className={td}>{days(p.avg_days_to_pay)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

/** One company's (or supplier's) bills, totals and monthly trend. */
export function PartyHistoryPage({ side }: { side: Side }) {
  const id = Number(useParams().id);
  const { search } = useLocation();
  const { period, label } = usePeriod();
  const history = usePartyHistory(side, id, period);
  const words = WORDS[side];
  const billPath = side === "customers" ? "/bills" : "/purchases";
  const editPath = side === "customers" ? `/companies/${id}` : `/suppliers/${id}`;

  return (
    <>
      <Link to={{ pathname: `/reports/${side}`, search }} className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline">
        <ArrowLeft className="size-4" /> Reports · {side === "customers" ? "Customers" : "Suppliers"}
      </Link>
      {history.isPending ? (
        <FullPageSpinner />
      ) : history.isError ? (
        <Alert tone="error">{errorMessage(history.error)}</Alert>
      ) : (
        <>
          <PageHeader
            title={history.data.name}
            description={history.data.gstin ? `GSTIN ${history.data.gstin}` : undefined}
            action={
              <Link to={editPath} className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2.5 text-[15px] font-medium text-brand-700 ring-1 ring-slate-300 hover:bg-brand-50">
                <Pencil className="size-4" aria-hidden /> {words.party} details
              </Link>
            }
          />
          <Toolbar>
            <PeriodPicker />
          </Toolbar>
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label={`${words.amount} in ${label}`} value={`₹${money(history.data.total)}`} note={`${history.data.bills} bills`} />
              <Stat label="GST on these bills" value={`₹${money(history.data.gst)}`} />
              <Stat label={`${words.owed} (all bills so far)`} value={`₹${money(history.data.outstanding)}`} />
              <Stat label="Avg. days to pay" value={days(history.data.avg_days_to_pay)} note="Bills paid in full" />
            </div>
            <Card title={`Monthly ${words.verb}`}>
              <MonthlyBars name={words.amount} data={history.data.monthly.map((m) => ({ label: m.label, value: apiPaise(m.total) }))} />
            </Card>
            {history.data.bill_list.length === 0 ? (
              <p className="text-[15px] text-slate-600">No bills in {label}.</p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
                <table className="w-full min-w-[560px] text-right text-[15px] tabular-nums">
                  <thead className="bg-slate-50 text-sm text-slate-600">
                    <tr>
                      <th className={`${th} text-left`}>Bill no.</th>
                      <th className={`${th} text-left`}>Date</th>
                      <th className={th}>Total</th>
                      <th className={th}>GST</th>
                      <th className={th}>{words.owed}</th>
                      <th className={th}>Paid after</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {history.data.bill_list.map((b) => (
                      <tr key={b.id} className="hover:bg-brand-50/60">
                        <td className={`${td} text-left`}>
                          <Link to={`${billPath}/${b.id}`} className="font-semibold text-brand-800 hover:underline">
                            {b.number}
                          </Link>
                        </td>
                        <td className={`${td} text-left`}>{displayDate(b.bill_date)}</td>
                        <td className={td}>{money(b.total)}</td>
                        <td className={td}>{money(b.gst)}</td>
                        <td className={td}>{apiPaise(b.balance) ? money(b.balance) : "—"}</td>
                        <td className={td}>{days(b.days_to_pay)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </>
  );
}
