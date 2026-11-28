/**
 * The bill on screen, laid out like the Excel bill: an editor (BillEditor) and a
 * read-only view (BillView). Only the white cells of the editor can be typed in.
 */

import { Plus } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { Alert, Button, BrandMark } from "../../components/ui";
import { enterMovesToNext, useWarnBeforeLeaving } from "../../lib/forms";
import type { BusinessProfileOut } from "../business/api";
import type { Material } from "../materials/api";
import type { Party } from "../parties/api";
import type { Bill, BillInput } from "./api";
import { useNumbering } from "./api";
import {
  amountInWords,
  apiPaise,
  displayDate,
  fyOf,
  gstLines,
  lineAmount,
  parsePaise,
  parseQtyMilli,
  parseRateHundredths,
  rupees,
  todayIso,
} from "./calc";
import { descriptionRows, ITEM_ROWS, linesAllowedFrom } from "./itemLines";
import { MaterialInput } from "./MaterialInput";

export const MAX_ITEMS = 12;
const MAX_DESCRIPTION = 80;

type Row = { description: string; hsn_sac: string; qty: string; unit: string; rate: string; amount: string };
type RowErrors = Partial<Record<keyof Row, string>>;

const EMPTY_ROW: Row = { description: "", hsn_sac: "", qty: "", unit: "", rate: "", amount: "" };

const CELL = "border border-slate-400";
const INPUT =
  "block w-full bg-transparent px-2 py-1.5 text-[15px] text-slate-900 outline-none placeholder:text-slate-300 focus:bg-brand-50 focus:ring-2 focus:ring-inset focus:ring-brand-500";

/** "2.500" → "2.5", "25000.00" → "25000" (for editing). */
function trimNumber(text: string | null) {
  if (!text) return "";
  return text.includes(".") ? text.replace(/\.?0+$/, "") : text;
}

function rowsFromBill(bill?: Bill): Row[] {
  const rows: Row[] = (bill?.items ?? []).map((item) => ({
    description: item.description,
    hsn_sac: item.hsn_sac,
    qty: trimNumber(item.qty),
    unit: item.unit,
    rate: trimNumber(item.rate),
    amount: item.qty && item.rate ? "" : trimNumber(item.amount),
  }));
  while (rows.length < MAX_ITEMS) rows.push({ ...EMPTY_ROW });
  return rows;
}

const isFilled = (row: Row) => Object.values(row).some((v) => v.trim() !== "");

/** ``oneLineBefore``: the bill is older than this date, so each item keeps to one line. */
function rowErrors(row: Row, oneLineBefore: string | null): RowErrors {
  const errors: RowErrors = {};
  const text = row.description.trim();
  if (!text) errors.description = "Enter the description";
  else if (oneLineBefore && /\n/.test(text))
    errors.description = `Bills dated before ${displayDate(oneLineBefore)} keep each item to one line`;
  else if (oneLineBefore && text.length > MAX_DESCRIPTION)
    errors.description = `Keep it to ${MAX_DESCRIPTION} characters so it fits on the bill`;
  if (row.hsn_sac.trim() && !/^[0-9]{4}$/.test(row.hsn_sac.trim()))
    errors.hsn_sac = "The HSN/SAC code must be 4 digits, or left empty";
  if (row.qty.trim() && !parseQtyMilli(row.qty)) errors.qty = "Not a valid quantity";
  if (row.rate.trim() && parsePaise(row.rate) === null) errors.rate = "Not a valid rate";
  const { paise, computed } = lineAmount(row.qty, row.rate, row.amount);
  if (!computed && paise === null)
    errors.amount = row.amount.trim() ? "Not a valid amount" : "Enter the amount (or quantity and rate)";
  return errors;
}

/** Business header + bill number/date row, shared by the editor and the view. */
function SheetTop({
  business,
  numberText,
  date,
}: {
  business: BusinessProfileOut;
  numberText: ReactNode;
  date: ReactNode;
}) {
  return (
    <>
      <p className="border-b-2 border-slate-800 py-1 text-center text-sm font-bold italic">TAX INVOICE</p>
      <div className="flex items-center gap-4 border-b-2 border-slate-800 px-4 py-3">
        <BrandMark className="size-14 text-2xl" />
        <div className="flex-1 text-center">
          <p className="text-2xl font-bold text-slate-900">{business.name}</p>
          <p className="text-sm font-semibold text-slate-800">{business.address}</p>
          {business.email && <p className="text-sm text-slate-700 underline">{business.email}</p>}
          <p className="text-sm text-slate-700 underline">Phone No:{business.phone}</p>
        </div>
        <div className="w-14" aria-hidden />
      </div>
      <div className="grid grid-cols-1 gap-x-6 gap-y-2 border-b-2 border-slate-800 px-4 py-2.5 text-[15px] font-bold sm:grid-cols-[1fr_auto]">
        <p>GSTIN:{business.gstin}</p>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <span className="flex items-center gap-1">Serial no. of Invoice:{numberText}</span>
          <span className="flex items-center gap-1">DATE:{date}</span>
        </div>
      </div>
    </>
  );
}

type PartyLines = {
  name: string;
  address1: string;
  address2: string;
  address3: string;
  state: string;
  gstin: string;
};

function PartyBlock({
  title,
  party,
  picker,
  note,
}: {
  title: string;
  party?: PartyLines;
  picker?: ReactNode;
  note?: ReactNode;
}) {
  return (
    <div className="px-4 py-2.5 text-sm leading-6 text-slate-800">
      <p className="font-bold">{title}</p>
      {picker ?? <p className="text-base font-bold">{party?.name}</p>}
      {party ? (
        <>
          {[party.address1, party.address2, party.address3].filter(Boolean).map((line) => (
            <p key={line}>{line}</p>
          ))}
          <p>{party.state}</p>
          <p>GST No:{party.gstin}</p>
        </>
      ) : (
        <p className="text-slate-400">Choose the company to bill.</p>
      )}
      {note}
    </div>
  );
}

function ItemsHead() {
  return (
    <thead>
      <tr className="bg-slate-50 text-sm font-bold text-slate-900">
        <th className={`${CELL} w-12 px-1 py-2`}>S.No</th>
        <th className={`${CELL} px-2 py-2`}>Description</th>
        <th className={`${CELL} w-24 px-1 py-2`}>HSN/SAC code</th>
        <th className={`${CELL} w-20 px-1 py-2`}>Qty</th>
        <th className={`${CELL} w-20 px-1 py-2`}>unit</th>
        <th className={`${CELL} w-28 px-1 py-2`}>Rate</th>
        <th className={`${CELL} w-32 px-1 py-2`}>AMOUNT</th>
      </tr>
    </thead>
  );
}

function Totals({
  subtotal,
  taxLines,
  total,
  gstRateCell,
}: {
  subtotal: number | null;
  taxLines: { label: string; paise: number }[];
  total: number | null;
  gstRateCell?: ReactNode;
}) {
  const money = (paise: number | null) => (paise === null ? "—" : rupees(paise));
  return (
    <div className="grid gap-4 border-t-2 border-slate-800 px-4 py-3 sm:grid-cols-[1fr_auto]">
      <div className="text-sm text-slate-700">{gstRateCell}</div>
      <dl className="grid min-w-72 grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-[15px]">
        <dt className="text-slate-700">Sub total</dt>
        <dd className="text-right font-semibold tabular-nums">{money(subtotal)}</dd>
        {taxLines.map((line) => (
          <div key={line.label} className="contents">
            <dt className="text-slate-700">{line.label.replace("Add:  ", "Add: ")}</dt>
            <dd className="text-right tabular-nums">{rupees(line.paise)}</dd>
          </div>
        ))}
        <dt className="border-t border-slate-300 pt-1 font-bold">Total</dt>
        <dd className="border-t border-slate-300 pt-1 text-right text-lg font-bold tabular-nums">
          {money(total)}
        </dd>
      </dl>
    </div>
  );
}

export function BillEditor({
  business,
  companies,
  materials,
  bill,
  onSubmit,
  pending,
  error,
  actions,
}: {
  business: BusinessProfileOut;
  companies: Party[];
  materials: Material[];
  bill?: Bill;
  onSubmit: (input: BillInput) => void;
  pending: boolean;
  error?: string;
  actions?: ReactNode;
}) {
  const [companyId, setCompanyId] = useState(bill ? String(bill.company_id) : "");
  const [billDate, setBillDate] = useState(bill?.bill_date ?? todayIso());
  const [gstRate, setGstRate] = useState(bill ? trimNumber(bill.gst_rate) : "18");
  const [rows, setRows] = useState<Row[]>(() => rowsFromBill(bill));
  const [showErrors, setShowErrors] = useState(false);
  const [dirty, setDirty] = useState(false);

  const numbering = useNumbering(fyOf(billDate || todayIso()), !bill);

  useWarnBeforeLeaving(dirty && !pending);

  const company = companies.find((c) => String(c.id) === companyId);
  const intraState = company ? company.state_code === business.gstin.slice(0, 2) : null;
  const rateHundredths = parseRateHundredths(gstRate);

  // Bills from the last 6 months (and new ones) may have items of several lines.
  const linesFrom = linesAllowedFrom(todayIso());
  const multiline = !billDate || billDate >= linesFrom;
  const filled = rows.map(isFilled);
  const amounts = rows.map((r) => lineAmount(r.qty, r.rate, r.amount));
  const errors = rows.map((r, i) => (filled[i] ? rowErrors(r, multiline ? null : linesFrom) : {}));
  const linesUsed = rows.reduce((sum, r, i) => sum + (filled[i] ? descriptionRows(r.description) : 0), 0);
  const allAmountsKnown = rows.every((_, i) => !filled[i] || amounts[i].paise !== null);
  const subtotal = allAmountsKnown
    ? rows.reduce((sum, _, i) => sum + (filled[i] ? (amounts[i].paise ?? 0) : 0), 0)
    : null;
  const taxLines =
    subtotal !== null && rateHundredths !== null && intraState !== null
      ? gstLines(subtotal, rateHundredths, intraState)
      : [];
  const total =
    subtotal !== null && taxLines.length ? subtotal + taxLines.reduce((s, l) => s + l.paise, 0) : null;

  const formProblems = [
    !company && "Choose the company to bill.",
    !billDate && "Choose the date.",
    rateHundredths === null && "Enter a GST rate between 0 and 100.",
    !filled.some(Boolean) && "Add at least one item.",
    multiline &&
      linesUsed > ITEM_ROWS &&
      `The items need ${linesUsed} lines on the bill, but it has room for ${ITEM_ROWS}. Shorten a description or remove an item.`,
    errors.some((e) => Object.keys(e).length) && "Some item cells need fixing (marked in red).",
  ].filter(Boolean) as string[];

  const update = (index: number, changes: Partial<Row>) => {
    setDirty(true);
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...changes } : row)));
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setShowErrors(true);
    if (formProblems.length || !company) return;
    onSubmit({
      company_id: company.id,
      bill_date: billDate,
      gst_rate: gstRate.trim(),
      items: rows.filter(isFilled).map((r) => {
        const computed = lineAmount(r.qty, r.rate, r.amount).computed;
        return {
          description: r.description.trim(),
          hsn_sac: r.hsn_sac.trim(),
          qty: r.qty.trim() ? r.qty.replace(/[,\s]/g, "") : null,
          unit: r.unit.trim(),
          rate: r.rate.trim() ? r.rate.replace(/[,\s]/g, "") : null,
          amount: computed ? null : r.amount.replace(/[,\s]/g, ""),
        };
      }),
    });
  };

  const numberText = bill
    ? bill.number_text
    : numbering.data
      ? `${String(numbering.data.next_number).padStart(3, "0")}`
      : "…";

  const cellError = (i: number, field: keyof Row) => (showErrors ? errors[i][field] : undefined);
  const errorRing = (message?: string) => (message ? "bg-red-50 ring-2 ring-inset ring-red-400" : "");

  return (
    <form onSubmit={submit} onKeyDown={enterMovesToNext} noValidate className="space-y-4">
      {error && <Alert tone="error">{error}</Alert>}
      {showErrors && formProblems.length > 0 && (
        <Alert tone="error">
          <ul className="list-disc pl-4">
            {formProblems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Alert>
      )}

      <div className="overflow-x-auto rounded-sm">
        <div className="paper min-w-[760px] border-2 border-slate-800 bg-white">
          <SheetTop
            business={business}
            numberText={
              <span className={bill ? "" : "text-brand-700"} title={bill ? undefined : "Given when you save"}>
                {numberText}
              </span>
            }
            date={
              <input
                type="date"
                aria-label="Bill date"
                value={billDate}
                onChange={(e) => {
                  setDirty(true);
                  setBillDate(e.target.value);
                }}
                className={`rounded border border-slate-300 px-2 py-1 text-[15px] font-normal ${errorRing(
                  showErrors && !billDate ? "x" : undefined,
                )}`}
              />
            }
          />
          <div className="grid grid-cols-2 divide-x-2 divide-slate-800 border-b-2 border-slate-800">
            <PartyBlock
              title="Details of Receiver (Billed to)"
              party={
                company && {
                  ...company,
                  state: company.state_name,
                }
              }
              picker={
                <div className="my-1 flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Company"
                    value={companyId}
                    onChange={(e) => {
                      setDirty(true);
                      setCompanyId(e.target.value);
                    }}
                    className={`max-w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-base font-bold ${errorRing(
                      showErrors && !company ? "x" : undefined,
                    )}`}
                  >
                    <option value="">Choose a company…</option>
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <Link
                    to="/companies/new"
                    target="_blank"
                    className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline"
                  >
                    <Plus className="size-3.5" aria-hidden /> New company
                  </Link>
                </div>
              }
              note={
                company &&
                (company.email ? (
                  <p className="mt-1 text-slate-600">
                    Manager's email: <strong>{company.email}</strong>
                  </p>
                ) : (
                  <p className="mt-1 text-amber-700">
                    No manager's email saved.{" "}
                    <Link to={`/companies/${company.id}`} target="_blank" className="font-medium underline">
                      Add it
                    </Link>
                  </p>
                ))
              }
            />
            <PartyBlock
              title="Details of Consignee (Shipped to)"
              party={company && { ...company, state: company.state_name }}
            />
          </div>

          <table className="w-full border-collapse">
            <ItemsHead />
            <tbody>
              {rows.map((row, i) => {
                const amount = amounts[i];
                return (
                  <tr key={i} className="align-top">
                    <td className={`${CELL} px-1 py-1.5 text-center text-sm text-slate-500`}>
                      {filled[i] ? i + 1 : ""}
                    </td>
                    <td className={`${CELL} ${errorRing(cellError(i, "description"))}`}>
                      <MaterialInput
                        aria-label={`Item ${i + 1} description`}
                        value={row.description}
                        materials={materials}
                        multiline={multiline}
                        onChange={(description) => update(i, { description })}
                        onPick={(m) =>
                          update(i, {
                            description: m.name,
                            hsn_sac: row.hsn_sac || m.hsn_sac,
                            unit: row.unit || m.unit,
                          })
                        }
                        className={`${INPUT} font-semibold`}
                        placeholder={i === 0 ? "Type a material or service…" : ""}
                        title={cellError(i, "description")}
                      />
                    </td>
                    {(["hsn_sac", "qty", "unit", "rate"] as const).map((field) => (
                      <td key={field} className={`${CELL} ${errorRing(cellError(i, field))}`}>
                        <input
                          aria-label={`Item ${i + 1} ${field === "hsn_sac" ? "HSN/SAC code" : field}`}
                          value={row[field]}
                          inputMode={
                            field === "hsn_sac" ? "numeric" : field === "qty" || field === "rate" ? "decimal" : undefined
                          }
                          maxLength={field === "hsn_sac" ? 4 : undefined}
                          onChange={(e) => update(i, { [field]: e.target.value })}
                          className={`${INPUT} ${field === "qty" || field === "rate" ? "text-right" : ""}`}
                          title={cellError(i, field)}
                        />
                      </td>
                    ))}
                    <td className={`${CELL} ${errorRing(cellError(i, "amount"))}`}>
                      {amount.computed ? (
                        <p
                          className="px-2 py-1.5 text-right text-[15px] font-semibold text-slate-700 tabular-nums"
                          title="Quantity × rate"
                        >
                          {rupees(amount.paise ?? 0)}
                        </p>
                      ) : (
                        <input
                          aria-label={`Item ${i + 1} amount`}
                          value={row.amount}
                          inputMode="decimal"
                          onChange={(e) => update(i, { amount: e.target.value })}
                          className={`${INPUT} text-right font-semibold`}
                          title={cellError(i, "amount")}
                        />
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <Totals
            subtotal={subtotal}
            taxLines={taxLines}
            total={total}
            gstRateCell={
              <div className="space-y-2">
                <label className="flex items-center gap-2 font-medium text-slate-800">
                  GST rate
                  <input
                    value={gstRate}
                    inputMode="decimal"
                    onChange={(e) => {
                      setDirty(true);
                      setGstRate(e.target.value);
                    }}
                    className={`w-20 rounded border border-slate-300 px-2 py-1 text-right ${errorRing(
                      showErrors && rateHundredths === null ? "x" : undefined,
                    )}`}
                  />
                  %
                </label>
                <p>
                  {intraState === null
                    ? "Choose a company to see the GST split."
                    : intraState
                      ? "Same state as us: CGST + SGST (half each)."
                      : "Other state: IGST."}
                </p>
              </div>
            }
          />
          <p className="border-t-2 border-slate-800 px-4 py-2.5 text-[15px] font-bold">
            Amount in Words: {total !== null ? amountInWords(total) : ""}
          </p>
        </div>
      </div>

      <div className="space-y-1 text-sm text-slate-600">
        <p>
          Up to {MAX_ITEMS} items. Fill <strong>Qty</strong> and <strong>Rate</strong> to calculate the
          amount, or type the <strong>Amount</strong> directly.
        </p>
        {multiline ? (
          <p>
            Press <strong>Shift + Enter</strong> in a description to add a line under the same item. Long
            descriptions carry on in the next line by themselves.{" "}
            <span className={linesUsed > ITEM_ROWS ? "font-bold text-red-700" : "font-semibold text-slate-800"}>
              Lines used: {linesUsed} of {ITEM_ROWS}
            </span>
          </p>
        ) : (
          <p>Bills dated before {displayDate(linesFrom)} keep each item to one line.</p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={pending}>
          {bill ? "Save changes" : "Save bill"}
        </Button>
        {actions}
      </div>
    </form>
  );
}

export function BillView({ bill, business }: { bill: Bill; business: BusinessProfileOut }) {
  const taxLines = bill.intra_state
    ? [
        { label: `Add: CGST ${trimNumber(String(Number(bill.gst_rate) / 2))}%`, paise: apiPaise(bill.cgst) },
        { label: `Add: SGST ${trimNumber(String(Number(bill.gst_rate) / 2))}%`, paise: apiPaise(bill.sgst) },
      ]
    : [{ label: `Add: IGST ${trimNumber(bill.gst_rate)}%`, paise: apiPaise(bill.igst) }];
  const party = {
    name: bill.company_name,
    address1: bill.company_address1,
    address2: bill.company_address2,
    address3: bill.company_address3,
    state: bill.company_state_name,
    gstin: bill.company_gstin,
  };
  const cancelled = bill.status === "cancelled";

  return (
    <div className="overflow-x-auto rounded-sm">
      <div className={`paper relative min-w-[760px] border-2 border-slate-800 bg-white ${cancelled ? "opacity-70" : ""}`}>
        {cancelled && (
          <p className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 -rotate-12 text-center text-6xl font-black tracking-widest text-red-600/30">
            CANCELLED
          </p>
        )}
        <SheetTop business={business} numberText={bill.number_text} date={displayDate(bill.bill_date)} />
        <div className="grid grid-cols-2 divide-x-2 divide-slate-800 border-b-2 border-slate-800">
          <PartyBlock title="Details of Receiver (Billed to)" party={party} />
          <PartyBlock title="Details of Consignee (Shipped to)" party={party} />
        </div>
        <table className="w-full border-collapse text-[15px]">
          <ItemsHead />
          <tbody>
            {bill.items.map((item) => (
              <tr key={item.line_no}>
                <td className={`${CELL} px-1 py-1.5 text-center`}>{item.line_no}</td>
                <td className={`${CELL} px-2 py-1.5 font-semibold whitespace-pre-line`}>{item.description}</td>
                <td className={`${CELL} px-2 py-1.5`}>{item.hsn_sac}</td>
                <td className={`${CELL} px-2 py-1.5 text-right`}>{trimNumber(item.qty)}</td>
                <td className={`${CELL} px-2 py-1.5`}>{item.unit}</td>
                <td className={`${CELL} px-2 py-1.5 text-right`}>
                  {item.rate ? rupees(apiPaise(item.rate)) : ""}
                </td>
                <td className={`${CELL} px-2 py-1.5 text-right font-semibold tabular-nums`}>
                  {rupees(apiPaise(item.amount))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Totals subtotal={apiPaise(bill.subtotal)} taxLines={taxLines} total={apiPaise(bill.total)} />
        <p className="border-t-2 border-slate-800 px-4 py-2.5 text-[15px] font-bold">
          Amount in Words: {bill.amount_in_words}
        </p>
      </div>
    </div>
  );
}
