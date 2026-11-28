import { ArrowLeft, Ban, Check, Copy, Download, Eye, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, buttonClasses, Card, ConfirmButton, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useBusiness } from "../business/api";
import { useAddMaterial, useMaterials } from "../materials/api";
import { BillPayments } from "../payments/BillPayments";
import { excelUrl, useBill, useCancelBill, useDeleteBill, useRestoreBill, type Bill } from "./api";
import { BillView } from "./BillSheet";
import { ExcelPreviewDialog } from "./ExcelPreview";
import { SignedCopyCard } from "./SignedCopyCard";

/** A description of several lines becomes a one-line material name. */
const oneLine = (text: string) => text.trim().replace(/\s+/g, " ");
const key = (name: string) => oneLine(name).toLowerCase();
const MAX_MATERIAL_NAME = 200;

/** Item names on this bill that aren't in Settings → Materials yet, with a one-click add. */
function NewMaterials({ bill }: { bill: Bill }) {
  const materials = useMaterials();
  const add = useAddMaterial();
  const [added, setAdded] = useState<string[]>([]);
  if (!materials.data) return null;
  const known = new Set(materials.data.map((m) => key(m.name)));
  const fresh = bill.items
    .map((i) => ({ ...i, description: oneLine(i.description) }))
    .filter(
      (i) =>
        i.description.length <= MAX_MATERIAL_NAME && !known.has(key(i.description)) && !added.includes(i.description),
    );
  if (fresh.length === 0 && added.length === 0) return null;
  return (
    <Card
      title="Add these items to Materials?"
      description="Then they're suggested while typing the next bill."
      className="mt-6"
    >
      <ul className="flex flex-wrap gap-2">
        {added.map((name) => (
          <li key={name} className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-sm text-emerald-800">
            <Check className="size-4" aria-hidden /> {name}
          </li>
        ))}
        {fresh.map((item) => (
          <li key={item.line_no}>
            <Button
              type="button"
              variant="secondary"
              className="rounded-full px-3 py-1.5 text-sm"
              onClick={() =>
                add.mutate(
                  { name: item.description, hsn_sac: item.hsn_sac, unit: item.unit },
                  { onSuccess: () => setAdded((a) => [...a, item.description]) },
                )
              }
            >
              <Plus className="size-4" aria-hidden /> {item.description}
            </Button>
          </li>
        ))}
      </ul>
      {add.isError && <p className="mt-2 text-sm text-red-600">{errorMessage(add.error)}</p>}
    </Card>
  );
}

function FileLocation({ path }: { path: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
      <span>Excel file:</span>
      <code className="rounded bg-slate-100 px-2 py-1 text-slate-800">{path}</code>
      <button
        type="button"
        onClick={() =>
          navigator.clipboard?.writeText(path).then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          })
        }
        className="inline-flex items-center gap-1 rounded px-1.5 py-1 font-medium text-brand-700 hover:bg-brand-50"
      >
        {copied ? <Check className="size-4" /> : <Copy className="size-4" />} {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

export function BillViewPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const message = (useLocation().state as { message?: string } | null)?.message;
  const business = useBusiness();
  const bill = useBill(id);
  const cancel = useCancelBill();
  const restore = useRestoreBill();
  const remove = useDeleteBill();
  const [previewing, setPreviewing] = useState(false);

  if (business.isPending || bill.isPending) return <FullPageSpinner />;
  const loadError = business.error ?? bill.error;
  if (loadError) return <Alert tone="error">{errorMessage(loadError)}</Alert>;
  const b = bill.data!;
  const cancelled = b.status === "cancelled";
  const actionError = cancel.error ?? restore.error ?? remove.error;

  return (
    <div className="mx-auto max-w-5xl">
      <Link
        to="/bills"
        className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
      >
        <ArrowLeft className="size-4" /> Sales bills
      </Link>
      <PageHeader
        title={`Bill ${b.number_text}${cancelled ? " (cancelled)" : ""}`}
        description={`${b.company_name} · year ${b.fy}`}
        action={
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setPreviewing(true)} className={buttonClasses("primary")}>
              <Eye className="size-4" aria-hidden /> Excel preview
            </button>
            <a href={excelUrl(b.id)} download className={buttonClasses("secondary")}>
              <Download className="size-4" aria-hidden /> Download Excel
            </a>
            {!cancelled && (
              <Link to={`/bills/${b.id}/edit`} className={buttonClasses("secondary")}>
                <Pencil className="size-4" aria-hidden /> Edit
              </Link>
            )}
          </div>
        }
      />

      <div className="mb-4 space-y-3">
        {message && <Alert tone="success">{message}</Alert>}
        {actionError && <Alert tone="error">{errorMessage(actionError)}</Alert>}
        <FileLocation path={b.file_location} />
      </div>

      <BillView bill={b} business={business.data!} />
      {previewing && (
        <ExcelPreviewDialog
          billId={b.id}
          title={`Bill ${b.number_text} · ${b.company_name}`}
          onClose={() => setPreviewing(false)}
        />
      )}

      <BillPayments bill={b} />

      <SignedCopyCard bill={b} />

      <NewMaterials bill={b} />

      <Card title={cancelled ? "This bill is cancelled" : "Cancel or delete"} className="mt-6">
        <div className="space-y-3 text-[15px] text-slate-700">
          {cancelled ? (
            <>
              <p>It keeps its number and isn't counted in totals. You can restore it.</p>
              <Button type="button" variant="secondary" loading={restore.isPending} onClick={() => restore.mutate(b.id)}>
                <RotateCcw className="size-4" aria-hidden /> Restore bill
              </Button>
            </>
          ) : (
            <>
              <p>
                <strong>Cancel</strong> keeps the bill number (GST bill numbers should have no gaps)
                but leaves it out of totals.
              </p>
              <ConfirmButton
                label={<><Ban className="size-4" aria-hidden /> Cancel this bill</>}
                question={`Cancel bill ${b.number_text}?`}
                confirmLabel="Yes, cancel it"
                pending={cancel.isPending}
                onConfirm={() => cancel.mutate(b.id)}
              />
            </>
          )}
          {b.payments.length > 0 && (
            <p className="pt-2 text-sm text-slate-500">
              To cancel or delete this bill, first remove its payments.
            </p>
          )}
          {b.can_delete && (
            <>
              <p className="pt-2">
                <strong>Delete</strong> is possible because this is the latest bill of the year. Its
                Excel file is removed and the next bill gets number {b.number_text} again.
              </p>
              <ConfirmButton
                label={<><Trash2 className="size-4" aria-hidden /> Delete this bill</>}
                question={`Delete bill ${b.number_text} and its Excel file?`}
                confirmLabel="Yes, delete"
                pending={remove.isPending}
                onConfirm={() =>
                  remove.mutate(b.id, {
                    onSuccess: () => navigate("/bills", { state: { message: `Deleted bill ${b.number_text}.` } }),
                  })
                }
              />
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
