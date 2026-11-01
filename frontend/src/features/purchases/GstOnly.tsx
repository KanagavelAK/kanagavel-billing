import { Eye, Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Alert, Button, Card, ConfirmButton, FullPageSpinner, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { enterMovesToNext } from "../../lib/forms";
import { apiPaise, displayDate, fyLabel, parsePaise, rupees, todayIso } from "../bills/calc";
import { gstEntryScanUrl, useDeleteGstEntry, useGstEntries, useSaveGstEntry, type GstEntry } from "./api";

/** Date and GST amount are all that is needed; the note is for finding it later. */
function EntryForm({ entry, onDone }: { entry?: GstEntry; onDone: () => void }) {
  const save = useSaveGstEntry();
  const [date, setDate] = useState(entry?.entry_date ?? todayIso());
  const [amount, setAmount] = useState(entry ? rupees(apiPaise(entry.amount)) : "");
  const [note, setNote] = useState(entry?.note ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const amountBox = useRef<HTMLInputElement>(null);

  useEffect(() => amountBox.current?.focus(), []);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const paise = parsePaise(amount);
    if (!date) return setProblem("Choose the bill's date.");
    if (paise === null || paise <= 0) return setProblem("Enter the GST amount, more than zero.");
    setProblem(null);
    save.mutate(
      { id: entry?.id, entry_date: date, amount: (paise / 100).toFixed(2), note: note.trim() },
      {
        onSuccess: () => {
          if (entry) return onDone();
          // Ready for the next paper bill: bills in a pile often share a date.
          setSaved(`₹${rupees(paise)} saved for ${displayDate(date)}. Enter the next one, or close.`);
          setAmount("");
          setNote("");
          amountBox.current?.focus();
        },
      },
    );
  };

  return (
    <form onSubmit={submit} onKeyDown={enterMovesToNext} noValidate className="space-y-3 rounded-lg border border-brand-200 bg-brand-50/40 p-4">
      {(problem || save.isError) && <Alert tone="error">{problem ?? errorMessage(save.error)}</Alert>}
      {saved && !problem && !save.isError && <Alert tone="success">{saved}</Alert>}
      <div className="grid gap-3 sm:grid-cols-[11rem_11rem_1fr]">
        <TextField label="Bill date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        <TextField ref={amountBox} label="GST amount (₹)" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        <TextField
          label="Note (optional)"
          maxLength={200}
          placeholder="e.g. supplier or bill no."
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
      <div className="flex gap-2">
        <Button type="submit" loading={save.isPending}>
          {entry ? "Save" : <><Plus className="size-4" aria-hidden /> Save GST amount</>}
        </Button>
        <Button type="button" variant="secondary" onClick={onDone}>
          {entry ? "Cancel" : "Close"}
        </Button>
      </div>
    </form>
  );
}

function EntryRow({ entry, onEdit }: { entry: GstEntry; onEdit: () => void }) {
  const remove = useDeleteGstEntry();
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5 text-[15px]">
      <span className="w-24 shrink-0 text-slate-700">{displayDate(entry.entry_date)}</span>
      <span className="w-28 shrink-0 text-right font-semibold text-slate-900 tabular-nums">₹{rupees(apiPaise(entry.amount))}</span>
      <span className="min-w-0 flex-1 basis-40 break-words text-slate-600">{entry.note || "—"}</span>
      <span className="flex flex-wrap items-center gap-1">
        {entry.has_scan && (
          <a
            href={gstEntryScanUrl(entry.id)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-md px-2 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-50"
          >
            <Eye className="size-4" aria-hidden /> View bill
          </a>
        )}
        <Button type="button" variant="ghost" className="px-2.5 py-1.5 text-sm" onClick={onEdit}>
          <Pencil className="size-4" aria-hidden /> Edit
        </Button>
        <ConfirmButton
          small
          label={<><Trash2 className="size-4" aria-hidden /> Remove</>}
          question={entry.has_scan ? "Remove this and its file?" : "Remove this?"}
          confirmLabel="Yes"
          pending={remove.isPending}
          onConfirm={() => remove.mutate(entry.id)}
        />
      </span>
      {remove.isError && <div className="w-full"><Alert tone="error">{errorMessage(remove.error)}</Alert></div>}
    </li>
  );
}

/** GST amounts of paper bills, saved without the bill's details. */
export function GstOnlySection({ fy, adding, onAddingChange }: { fy: number; adding: boolean; onAddingChange: (adding: boolean) => void }) {
  const entries = useGstEntries({ fy });
  const [editing, setEditing] = useState<number>();
  const all = entries.data ?? [];
  const sum = all.reduce((s, e) => s + apiPaise(e.amount), 0);

  if (!adding && !entries.isPending && !entries.isError && all.length === 0) return null;

  return (
    <Card
      title="GST only"
      description="GST amounts from paper bills, without the bill's other details. Counted as credit on the GST page, and not in what you owe suppliers."
      className="mb-6"
    >
      <div className="space-y-4">
        {adding && <EntryForm onDone={() => onAddingChange(false)} />}
        {entries.isPending ? (
          <FullPageSpinner />
        ) : entries.isError ? (
          <Alert tone="error">{errorMessage(entries.error)}</Alert>
        ) : all.length === 0 ? (
          <p className="text-[15px] text-slate-600">Nothing entered for {fyLabel(fy)} yet.</p>
        ) : (
          <div>
            <p className="text-sm text-slate-600">
              {all.length} entr{all.length === 1 ? "y" : "ies"} · GST <strong className="text-slate-900">₹{rupees(sum)}</strong>
            </p>
            <ul className="mt-1 divide-y divide-slate-100">
              {all.map((entry) =>
                editing === entry.id ? (
                  <li key={entry.id} className="py-2.5">
                    <EntryForm entry={entry} onDone={() => setEditing(undefined)} />
                  </li>
                ) : (
                  <EntryRow key={entry.id} entry={entry} onEdit={() => setEditing(entry.id)} />
                ),
              )}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}
