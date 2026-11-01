import { ArrowLeft, FolderInput, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, Card } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { enterMovesToNext, useWarnBeforeLeaving } from "../../lib/forms";
import { parsePaise, rupees } from "../bills/calc";
import { useSaveOldBill } from "./api";

const SCAN = /\.(pdf|jpe?g|png)$/i;
const MAX_BYTES = 15 * 1024 * 1024;

type Row = { key: string; file: File; url: string; date: string; amount: string; note: string; problem?: string };

const inputClass =
  "block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40";

/** Scans of old purchase bills: the app keeps the file and the GST amount typed from it. */
export function OldPurchasesPage() {
  const navigate = useNavigate();
  const save = useSaveOldBill();
  const [rows, setRows] = useState<Row[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [savedCount, setSavedCount] = useState(0);
  const filesInput = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);

  useWarnBeforeLeaving(rows.length > 0 && !saving);

  // The folder picker has no attribute in React's types, so it is set here.
  useEffect(() => {
    folderInput.current?.setAttribute("webkitdirectory", "");
  }, []);

  const urls = useRef(new Set<string>());
  useEffect(() => {
    const all = urls.current;
    return () => all.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  const addFiles = (e: ChangeEvent<HTMLInputElement>) => {
    const chosen = [...(e.target.files ?? [])];
    e.target.value = ""; // choosing the same files again still works
    const refused: string[] = [];
    const added: Row[] = [];
    for (const file of chosen) {
      const key = `${file.name}/${file.size}/${file.lastModified}`;
      if (rows.some((r) => r.key === key) || added.some((r) => r.key === key)) continue;
      if (!SCAN.test(file.name)) refused.push(`${file.name}: not a PDF, JPG or PNG`);
      else if (file.size > MAX_BYTES) refused.push(`${file.name}: bigger than 15 MB`);
      else {
        const url = URL.createObjectURL(file);
        urls.current.add(url);
        added.push({ key, file, url, date: "", amount: "", note: file.name.replace(/\.[^.]+$/, "").slice(0, 200) });
      }
    }
    setSkipped(refused);
    setSavedCount(0);
    setRows((current) => [...current, ...added]);
  };

  const change = (key: string, changes: Partial<Row>) =>
    setRows((current) => current.map((r) => (r.key === key ? { ...r, ...changes, problem: undefined } : r)));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const checked = rows.map((r) => {
      const paise = parsePaise(r.amount);
      if (!r.date) return { ...r, problem: "Enter the bill's date." };
      if (paise === null || paise <= 0) return { ...r, problem: "Enter the GST amount, more than zero." };
      return { ...r, problem: undefined };
    });
    setRows(checked);
    if (checked.some((r) => r.problem)) return;

    setSaving(true);
    let done = 0;
    const left: Row[] = [];
    for (const row of checked) {
      try {
        await save.mutateAsync({
          entry_date: row.date,
          amount: (parsePaise(row.amount)! / 100).toFixed(2),
          note: row.note.trim(),
          file: row.file,
        });
        done += 1;
      } catch (err) {
        left.push({ ...row, problem: errorMessage(err) ?? "Could not save this one." });
      }
    }
    setSaving(false);
    setRows(left);
    if (left.length === 0) {
      navigate("/purchases", { state: { message: `${done} old bill${done === 1 ? "" : "s"} saved.` } });
    } else {
      setSavedCount(done);
    }
  };

  const total = rows.reduce((s, r) => s + (parsePaise(r.amount) ?? 0), 0);

  return (
    <div className="mx-auto max-w-5xl">
      <Link to="/purchases" className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline">
        <ArrowLeft className="size-4" /> Purchase bills
      </Link>
      <PageHeader
        title="Upload old purchase bills"
        description="Choose the scanned bills (PDF, JPG or PNG). Open each one, then type its date and GST amount. The file is kept with the entry."
      />

      <input ref={filesInput} type="file" multiple accept=".pdf,.jpg,.jpeg,.png" className="hidden" onChange={addFiles} />
      <input ref={folderInput} type="file" multiple className="hidden" onChange={addFiles} />

      <div className="space-y-4">
        <Card>
          <div className="flex flex-wrap gap-3">
            <Button type="button" onClick={() => folderInput.current?.click()}>
              <FolderInput className="size-4" aria-hidden /> Choose a folder
            </Button>
            <Button type="button" variant="secondary" onClick={() => filesInput.current?.click()}>
              <Upload className="size-4" aria-hidden /> Choose files
            </Button>
          </div>
          <p className="mt-3 text-sm text-slate-600">
            Nothing is saved until you press Save. The browser may ask "Upload files to this site?": it only means this
            app on your own PC reads them. For a bill you want in full, with the supplier and amount to pay, use{" "}
            <Link to="/purchases/new" className="font-medium text-brand-700 underline">
              New purchase bill
            </Link>{" "}
            instead.
          </p>
        </Card>

        {skipped.length > 0 && (
          <Alert tone="info">
            Left out {skipped.length} file{skipped.length === 1 ? "" : "s"}:
            <ul className="mt-1 list-disc pl-4">
              {skipped.slice(0, 8).map((s) => (
                <li key={s}>{s}</li>
              ))}
              {skipped.length > 8 && <li>and {skipped.length - 8} more</li>}
            </ul>
          </Alert>
        )}
        {savedCount > 0 && (
          <Alert tone="success">
            {savedCount} saved. The bill{rows.length === 1 ? "" : "s"} below could not be saved; see the message on each.
          </Alert>
        )}

        {rows.length > 0 && (
          <form onSubmit={submit} onKeyDown={enterMovesToNext} noValidate>
            <Card title={`${rows.length} bill${rows.length === 1 ? "" : "s"} to save`}>
              <ul className="divide-y divide-slate-100">
                {rows.map((row) => (
                  <li key={row.key} className="py-3 first:pt-0">
                    <div className="grid items-end gap-3 sm:grid-cols-[6rem_10.5rem_9rem_1fr_auto]">
                      <a
                        href={row.url}
                        target="_blank"
                        rel="noreferrer"
                        title={row.file.name}
                        className="pb-2 text-sm font-medium text-brand-700 underline"
                      >
                        Open bill
                      </a>
                      <label className="text-sm font-medium text-slate-700">
                        <span className="mb-1 block">Bill date</span>
                        <input
                          type="date"
                          value={row.date}
                          onChange={(e) => change(row.key, { date: e.target.value })}
                          className={inputClass}
                        />
                      </label>
                      <label className="text-sm font-medium text-slate-700">
                        <span className="mb-1 block">GST amount (₹)</span>
                        <input
                          inputMode="decimal"
                          value={row.amount}
                          onChange={(e) => change(row.key, { amount: e.target.value })}
                          className={inputClass}
                        />
                      </label>
                      <label className="text-sm font-medium text-slate-700">
                        <span className="mb-1 block">Note</span>
                        <input
                          maxLength={200}
                          value={row.note}
                          onChange={(e) => change(row.key, { note: e.target.value })}
                          className={inputClass}
                        />
                      </label>
                      <Button
                        type="button"
                        variant="ghost"
                        className="px-2.5 py-2 text-sm text-red-700"
                        aria-label={`Leave out ${row.file.name}`}
                        title="Leave this one out"
                        onClick={() => setRows((current) => current.filter((r) => r.key !== row.key))}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </div>
                    {row.problem && <p className="mt-1.5 text-sm font-medium text-red-700">{row.problem}</p>}
                  </li>
                ))}
              </ul>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
                <p className="text-[15px] text-slate-700">
                  Total GST: <strong className="text-slate-900 tabular-nums">₹{rupees(total)}</strong>
                </p>
                <Button type="submit" loading={saving}>
                  Save {rows.length} bill{rows.length === 1 ? "" : "s"}
                </Button>
              </div>
            </Card>
          </form>
        )}
      </div>
    </div>
  );
}
