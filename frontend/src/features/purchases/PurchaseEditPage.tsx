import { ArrowLeft, Paperclip } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, buttonClasses, Card, FullPageSpinner, SelectField, TextAreaField, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { enterMovesToNext } from "../../lib/forms";
import { useBusiness } from "../business/api";
import { gstLines, parsePaise, parseRateHundredths, rupees, todayIso } from "../bills/calc";
import { useParties, type Party } from "../parties/api";
import { usePurchase, useSavePurchase, useUploadScan, type Purchase, type PurchaseInput } from "./api";

/** Paise from text that may start with "-" (round off). */
function signedPaise(text: string) {
  const t = text.replace(/[,\s]/g, "");
  if (!t) return 0;
  const negative = t.startsWith("-");
  const paise = parsePaise(negative ? t.slice(1) : t);
  return paise === null ? null : negative ? -paise : paise;
}

/** 1234567 paise -> "12345.67" for the API. */
function apiAmount(paise: number) {
  const abs = Math.abs(paise);
  return `${paise < 0 ? "-" : ""}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** "11800.00" -> "11800" for editing. */
const editable = (text: string) => text.replace(/\.00$/, "");

type Values = {
  supplier_id: string;
  bill_number: string;
  bill_date: string;
  due_date: string;
  description: string;
  taxable: string;
  gst_rate: string;
  cgst: string;
  sgst: string;
  igst: string;
  other_charges: string;
  notes: string;
};

function initialValues(bill: Purchase | undefined): Values {
  if (!bill) {
    return {
      supplier_id: "",
      bill_number: "",
      bill_date: todayIso(),
      due_date: "",
      description: "",
      taxable: "",
      gst_rate: "18",
      cgst: "",
      sgst: "",
      igst: "",
      other_charges: "",
      notes: "",
    };
  }
  return {
    supplier_id: String(bill.supplier_id),
    bill_number: bill.bill_number,
    bill_date: bill.bill_date,
    due_date: bill.due_date ?? "",
    description: bill.description,
    taxable: editable(bill.taxable),
    gst_rate: editable(bill.gst_rate),
    cgst: editable(bill.cgst),
    sgst: editable(bill.sgst),
    igst: editable(bill.igst),
    other_charges: bill.other_charges === "0.00" ? "" : editable(bill.other_charges),
    notes: bill.notes,
  };
}

/** CGST/SGST (supplier in our state) or IGST, worked out from the taxable value and rate. */
function autoTaxes(taxable: number | null, rate: number | null, intra: boolean) {
  if (taxable === null || rate === null) return { cgst: 0, sgst: 0, igst: 0 };
  const lines = gstLines(taxable, rate, intra);
  return intra ? { cgst: lines[0].paise, sgst: lines[1].paise, igst: 0 } : { cgst: 0, sgst: 0, igst: lines[0].paise };
}

function PurchaseForm({
  bill,
  suppliers,
  businessState,
  onSaved,
}: {
  bill: Purchase | undefined;
  suppliers: Party[];
  businessState: string;
  onSaved: (saved: Purchase, scanError?: string) => void;
}) {
  const save = useSavePurchase(bill?.id);
  const upload = useUploadScan();
  const [values, setValues] = useState(() => initialValues(bill));
  const [problem, setProblem] = useState<string>();
  const [scan, setScan] = useState<File>();
  const scanInput = useRef<HTMLInputElement>(null);
  const set = (field: keyof Values) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [field]: e.target.value }));

  const supplier = suppliers.find((s) => String(s.id) === values.supplier_id);
  const intra = supplier ? supplier.state_code === businessState : true;
  const taxable = parsePaise(values.taxable);
  const rate = parseRateHundredths(values.gst_rate);
  const auto = autoTaxes(taxable, rate, intra);
  // An existing bill whose taxes differ from the worked-out ones was typed by hand: keep that.
  const [manual, setManual] = useState(() => {
    if (!bill) return false;
    const a = autoTaxes(parsePaise(bill.taxable), parseRateHundredths(bill.gst_rate), bill.intra_state);
    return (
      a.cgst !== parsePaise(bill.cgst) || a.sgst !== parsePaise(bill.sgst) || a.igst !== parsePaise(bill.igst)
    );
  });
  const taxes = manual
    ? { cgst: parsePaise(values.cgst || "0"), sgst: parsePaise(values.sgst || "0"), igst: parsePaise(values.igst || "0") }
    : auto;
  const other = signedPaise(values.other_charges);
  const parts = [taxable, taxes.cgst, taxes.sgst, taxes.igst, other];
  const total = parts.every((p) => p !== null) ? (parts as number[]).reduce((a, b) => a + b, 0) : null;

  const startManual = () => {
    setValues((v) => ({
      ...v,
      cgst: editable(apiAmount(auto.cgst)),
      sgst: editable(apiAmount(auto.sgst)),
      igst: editable(apiAmount(auto.igst)),
    }));
    setManual(true);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!supplier) return setProblem("Choose the supplier.");
    if (!values.bill_number.trim()) return setProblem("Enter the supplier's bill number.");
    if (!values.bill_date) return setProblem("Enter the bill date.");
    if (taxable === null) return setProblem("Enter the taxable value (the amount before GST).");
    if (rate === null) return setProblem("Enter the GST rate, e.g. 18.");
    if (taxes.cgst === null || taxes.sgst === null || taxes.igst === null) return setProblem("Check the GST amounts.");
    if (other === null) return setProblem("Check the other charges / round off.");
    if (total === null || total <= 0) return setProblem("The bill total must be more than zero.");
    setProblem(undefined);
    const body: PurchaseInput = {
      supplier_id: supplier.id,
      bill_number: values.bill_number.trim(),
      bill_date: values.bill_date,
      due_date: values.due_date || null,
      description: values.description.trim(),
      taxable: apiAmount(taxable),
      gst_rate: values.gst_rate.replace(/[,\s]/g, ""),
      cgst: apiAmount(taxes.cgst),
      sgst: apiAmount(taxes.sgst),
      igst: apiAmount(taxes.igst),
      other_charges: apiAmount(other),
      notes: values.notes.trim(),
    };
    save.mutate(body, {
      onSuccess: (saved) => {
        if (!scan) return onSaved(saved);
        upload.mutate(
          { id: saved.id, file: scan },
          { onSuccess: () => onSaved(saved), onError: (err) => onSaved(saved, errorMessage(err)) },
        );
      },
    });
  };

  const money = (paise: number | null) => (paise === null ? "—" : `₹${rupees(paise)}`);

  return (
    <form onSubmit={submit} onKeyDown={enterMovesToNext} noValidate className="space-y-6">
      {(problem || save.isError) && <Alert tone="error">{problem ?? errorMessage(save.error)}</Alert>}

      <Card title="Bill details">
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            className="sm:col-span-2"
            label="Supplier"
            value={values.supplier_id}
            onChange={set("supplier_id")}
            hint={
              <>
                Not in the list?{" "}
                <Link to="/suppliers/new" target="_blank" className="font-medium text-brand-700 underline">
                  Add a supplier
                </Link>{" "}
                (opens a new tab; it shows up here when you come back).
              </>
            }
          >
            <option value="">Choose…</option>
            {suppliers.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </SelectField>
          <TextField label="Supplier's bill no." value={values.bill_number} onChange={set("bill_number")} maxLength={40} />
          <TextField label="Bill date" type="date" max={todayIso()} value={values.bill_date} onChange={set("bill_date")} />
          <TextField
            label="Pay by (optional)"
            type="date"
            min={values.bill_date}
            value={values.due_date}
            onChange={set("due_date")}
            hint="If the supplier gave a due date. Shown as overdue after it."
          />
          <TextField
            label="What was bought (optional)"
            value={values.description}
            onChange={set("description")}
            maxLength={300}
            placeholder="e.g. MS rods, bearings"
          />
        </div>
      </Card>

      <Card
        title="Amounts"
        description={
          supplier
            ? intra
              ? "This supplier is in your state, so the bill has CGST + SGST."
              : "This supplier is in another state, so the bill has IGST."
            : "Type the amounts as printed on the supplier's bill."
        }
      >
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField label="Taxable value (₹)" inputMode="decimal" value={values.taxable} onChange={set("taxable")} hint="The amount before GST" />
          <TextField label="GST rate (%)" inputMode="decimal" value={values.gst_rate} onChange={set("gst_rate")} />
          <TextField
            label="Other charges / round off (₹)"
            inputMode="decimal"
            value={values.other_charges}
            onChange={set("other_charges")}
            hint="Freight, packing… Use − for a round off, e.g. -0.40"
          />
        </div>

        <div className="mt-5 rounded-lg bg-slate-50 px-4 py-3">
          {manual ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <TextField label="CGST (₹)" inputMode="decimal" value={values.cgst} onChange={set("cgst")} />
              <TextField label="SGST (₹)" inputMode="decimal" value={values.sgst} onChange={set("sgst")} />
              <TextField label="IGST (₹)" inputMode="decimal" value={values.igst} onChange={set("igst")} />
              <button
                type="button"
                onClick={() => setManual(false)}
                className="text-left text-sm font-medium text-brand-700 hover:underline sm:col-span-3"
              >
                Work the GST out from the rate again
              </button>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-x-8 gap-y-2 text-[15px]">
              {intra ? (
                <>
                  <span>CGST {money(auto.cgst)}</span>
                  <span>SGST {money(auto.sgst)}</span>
                </>
              ) : (
                <span>IGST {money(auto.igst)}</span>
              )}
              <button type="button" onClick={startManual} className="text-sm font-medium text-brand-700 hover:underline">
                The bill shows different GST amounts? Type them in
              </button>
            </div>
          )}
          <p className="mt-3 border-t border-slate-200 pt-3 text-lg">
            Total <strong className="tabular-nums">{money(total)}</strong>
            <span className="ml-2 text-sm text-slate-500">— check it matches the supplier's bill</span>
          </p>
        </div>
      </Card>

      <Card title="Scanned copy and notes">
        <div className="space-y-4">
          {bill ? (
            <p className="text-[15px] text-slate-600">Upload or replace the scanned copy on the bill's page.</p>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <Button type="button" variant="secondary" onClick={() => scanInput.current?.click()}>
                <Paperclip className="size-4" aria-hidden /> {scan ? "Choose another file" : "Attach the scanned bill (optional)"}
              </Button>
              {scan && <span className="text-[15px] text-slate-700">{scan.name}</span>}
              <input
                ref={scanInput}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                className="hidden"
                onChange={(e) => {
                  setScan(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <p className="w-full text-sm text-slate-500">PDF, JPG or PNG, up to 15 MB.</p>
            </div>
          )}
          <TextAreaField label="Notes (optional)" rows={3} value={values.notes} onChange={set("notes")} maxLength={500} />
        </div>
      </Card>

      <div className="flex flex-wrap gap-3">
        <Button type="submit" loading={save.isPending || upload.isPending}>
          Save purchase bill
        </Button>
        <Link to={bill ? `/purchases/${bill.id}` : "/purchases"} className={buttonClasses("secondary")}>
          Cancel
        </Link>
      </div>
    </form>
  );
}

/** New purchase bill (``/purchases/new``) or edit (``/purchases/:id/edit``). */
export function PurchaseEditPage() {
  const { id: idParam } = useParams();
  const id = idParam ? Number(idParam) : undefined;
  const navigate = useNavigate();
  const business = useBusiness();
  // Picks up suppliers added in another tab when coming back here.
  const suppliers = useParties("suppliers", { refetchOnWindowFocus: true });
  const bill = usePurchase(id);

  if (business.isPending || suppliers.isPending || (id !== undefined && bill.isPending)) return <FullPageSpinner />;
  const loadError = business.error ?? suppliers.error ?? bill.error;
  if (loadError) return <Alert tone="error">{errorMessage(loadError)}</Alert>;

  const back = id === undefined ? "/purchases" : `/purchases/${id}`;
  return (
    <div className="mx-auto max-w-4xl">
      <Link to={back} className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline">
        <ArrowLeft className="size-4" /> {id === undefined ? "Purchase bills" : `Bill ${bill.data?.bill_number}`}
      </Link>
      <PageHeader
        title={id === undefined ? "New purchase bill" : `Edit purchase bill ${bill.data?.bill_number}`}
        description="Type it in from the supplier's bill."
      />
      {suppliers.data!.length === 0 ? (
        <Alert tone="info">
          Add the supplier first.{" "}
          <Link to="/suppliers/new" className="font-medium underline">
            Add supplier
          </Link>
        </Alert>
      ) : (
        <PurchaseForm
          key={bill.data?.id ?? "new"}
          bill={bill.data}
          suppliers={suppliers.data!}
          businessState={business.data!.state_code}
          onSaved={(saved, scanError) =>
            navigate(`/purchases/${saved.id}`, {
              state: scanError
                ? { error: `Bill saved, but the scan wasn't: ${scanError}` }
                : { message: `Purchase bill ${saved.bill_number} saved.` },
            })
          }
        />
      )}
    </div>
  );
}
