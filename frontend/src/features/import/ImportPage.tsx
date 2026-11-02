import { FolderOpen, Upload } from "lucide-react";
import { useMemo, useState, type ChangeEvent } from "react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, Card } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { apiPaise, displayDate, fyLabel, rupees } from "../bills/calc";
import { useCommitImport, usePreviewImport, type ImportStatus, type PreviewRow } from "./api";

const STATUS: Record<ImportStatus, { label: string; className: string }> = {
  ready: { label: "Ready", className: "bg-emerald-100 text-emerald-800" },
  check: { label: "Check", className: "bg-amber-100 text-amber-800" },
  exists: { label: "Already in app", className: "bg-slate-100 text-slate-600" },
  error: { label: "Can't read", className: "bg-red-100 text-red-800" },
};

const importable = (row: PreviewRow) => row.status === "ready" || row.status === "check";

function isExcel(file: File) {
  return /\.xlsx?$/i.test(file.name) && !file.name.startsWith("~$");
}

/** All Bills holds every bill of the year; reading the company folders too would count them twice. */
function inAllBills(file: File) {
  return file.webkitRelativePath.split("/").includes("All Bills");
}

function PickFiles({ onPick, busy }: { onPick: (files: File[], ignored: number) => void; busy: boolean }) {
  const pick = (e: ChangeEvent<HTMLInputElement>) => {
    const chosen = Array.from(e.target.files ?? []);
    const all = chosen.some(inAllBills) ? chosen.filter(inAllBills) : chosen;
    e.target.value = ""; // choosing the same folder again still fires
    if (all.length) onPick(all.filter(isExcel), all.filter((f) => !isExcel(f)).length);
  };
  const label = (primary: boolean) =>
    `inline-flex cursor-pointer items-center gap-2 rounded-lg px-4 py-2.5 text-[15px] font-semibold shadow-sm ${
      primary ? "bg-brand-700 text-white hover:bg-brand-800" : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
    } ${busy ? "pointer-events-none opacity-60" : ""}`;
  return (
    <Card
      title="1. Choose the old bills"
      description="Pick a whole year folder (for example 2025) from the PC. If it has an All Bills folder, only that folder is read. Nothing is saved until you press Import."
    >
      <div className="flex flex-wrap gap-3">
        <label className={label(true)}>
          <FolderOpen className="size-4" aria-hidden /> Choose year folder
          <input
            type="file"
            className="sr-only"
            multiple
            ref={(el) => el?.setAttribute("webkitdirectory", "")}
            onChange={pick}
          />
        </label>
        <label className={label(false)}>
          <Upload className="size-4" aria-hidden /> Choose files
          <input type="file" className="sr-only" multiple accept=".xlsx,.xls" onChange={pick} />
        </label>
      </div>
      <p className="mt-3 text-sm text-slate-600">
        The browser may ask "Upload files to this site?". It only means this app on your own PC
        reads them; nothing goes on the internet.
      </p>
    </Card>
  );
}

function Counts({ rows }: { rows: PreviewRow[] }) {
  const count = (s: ImportStatus) => rows.filter((r) => r.status === s).length;
  return (
    <div className="flex flex-wrap gap-2 text-sm">
      {(Object.keys(STATUS) as ImportStatus[]).map((s) =>
        count(s) ? (
          <span key={s} className={`rounded-full px-2.5 py-1 font-medium ${STATUS[s].className}`}>
            {STATUS[s].label}: {count(s)}
          </span>
        ) : null,
      )}
    </div>
  );
}

function Review({
  files,
  rows,
  onDone,
}: {
  files: File[];
  rows: PreviewRow[];
  onDone: () => void;
}) {
  const commit = useCommitImport();
  const [selected, setSelected] = useState(
    () => new Set(rows.filter((r) => r.status === "ready").map((r) => r.file_name)),
  );
  const [paid, setPaid] = useState(() => new Set(rows.filter(importable).map((r) => r.file_name)));
  const toggle = (set: Set<string>, name: string, on: boolean) => {
    const next = new Set(set);
    if (on) next.add(name);
    else next.delete(name);
    return next;
  };
  const chosen = rows.filter((r) => importable(r) && selected.has(r.file_name));
  const total = chosen.reduce((s, r) => s + apiPaise(r.total ?? "0"), 0);
  const newCompanies = new Set(chosen.filter((r) => r.company_is_new).map((r) => r.company_gstin || r.company_name));
  const allPaid = chosen.length > 0 && chosen.every((r) => paid.has(r.file_name));

  if (commit.isSuccess) {
    const result = commit.data;
    return (
      <Card title="Done">
        <div className="space-y-3">
          <Alert tone="success">
            Imported <strong>{result.imported}</strong> bill{result.imported === 1 ? "" : "s"}
            {result.marked_paid > 0 && <> ({result.marked_paid} marked as paid)</>}.
          </Alert>
          {result.companies_created.length > 0 && (
            <Alert tone="info">
              New companies added: {result.companies_created.join(", ")}. Open each one in{" "}
              <Link to="/companies" className="font-medium underline">
                Companies
              </Link>{" "}
              to add the manager's email.
            </Alert>
          )}
          {result.skipped.length > 0 && (
            <Alert tone="error">
              Not imported: <br />
              {result.skipped.map((s) => (
                <span key={s} className="block">
                  {s}
                </span>
              ))}
            </Alert>
          )}
          <div className="flex flex-wrap gap-3">
            <Link to="/bills" className="font-medium text-brand-700 underline">
              See the bills
            </Link>
            <button type="button" className="font-medium text-brand-700 underline" onClick={onDone}>
              Import another folder
            </button>
          </div>
        </div>
      </Card>
    );
  }

  return (
    <Card title="2. Check and import" description={`${files.length} Excel file${files.length === 1 ? "" : "s"} read.`}>
      <div className="space-y-4">
        <Counts rows={rows} />
        {rows.some((r) => r.status === "check") && (
          <Alert tone="info">
            Bills marked <strong>Check</strong> have a total in the file that doesn't match their
            items + GST. They are not ticked; open the file, and tick them only if the app's total
            is right.
          </Alert>
        )}
        <div className="-mx-5 overflow-x-auto sm:-mx-6">
          <table className="w-full text-left text-[15px]">
            <thead className="border-b border-slate-200 text-sm text-slate-500">
              <tr>
                <th className="py-2 pr-2 pl-5 font-medium sm:pl-6">Import</th>
                <th className="px-2 py-2 font-medium">Bill</th>
                <th className="px-2 py-2 font-medium">Company</th>
                <th className="px-2 py-2 text-right font-medium">Total</th>
                <th className="px-2 py-2 font-medium">
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      className="size-4"
                      checked={allPaid}
                      onChange={(e) =>
                        setPaid(new Set(e.target.checked ? rows.filter(importable).map((r) => r.file_name) : []))
                      }
                    />
                    Paid
                  </label>
                </th>
                <th className="py-2 pr-5 pl-2 font-medium sm:pr-6">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => {
                const can = importable(r);
                const on = can && selected.has(r.file_name);
                return (
                  <tr key={r.file_name} className={can ? "" : "text-slate-500"}>
                    <td className="py-2.5 pr-2 pl-5 align-top sm:pl-6">
                      <input
                        type="checkbox"
                        className="size-4"
                        aria-label={`Import ${r.file_name}`}
                        disabled={!can}
                        checked={on}
                        onChange={(e) => setSelected((s) => toggle(s, r.file_name, e.target.checked))}
                      />
                    </td>
                    <td className="px-2 py-2.5 align-top whitespace-nowrap">
                      {r.number_text ? (
                        <>
                          <span className="font-medium">{r.number_text}</span>
                          {r.bill_date && <div className="text-sm text-slate-500">{displayDate(r.bill_date)}</div>}
                        </>
                      ) : (
                        <span className="text-sm">{r.file_name}</span>
                      )}
                    </td>
                    <td className="px-2 py-2.5 align-top">
                      {r.company_name}
                      {r.company_is_new && can && (
                        <span className="ml-1.5 rounded bg-brand-50 px-1.5 py-0.5 text-[11px] font-semibold text-brand-800 uppercase">
                          New
                        </span>
                      )}
                      {r.tax_type && <div className="text-sm text-slate-500">{r.tax_type} {r.gst_rate && `${Number(r.gst_rate)}%`}</div>}
                    </td>
                    <td className="px-2 py-2.5 text-right align-top whitespace-nowrap">
                      {r.total ? rupees(apiPaise(r.total)) : ""}
                    </td>
                    <td className="px-2 py-2.5 align-top">
                      {can && (
                        <input
                          type="checkbox"
                          className="size-4"
                          aria-label={`Mark ${r.file_name} as paid`}
                          checked={paid.has(r.file_name)}
                          onChange={(e) => setPaid((s) => toggle(s, r.file_name, e.target.checked))}
                        />
                      )}
                    </td>
                    <td className="py-2.5 pr-5 pl-2 align-top text-sm sm:pr-6">
                      <span className={`rounded-full px-2 py-0.5 font-medium ${STATUS[r.status].className}`}>
                        {STATUS[r.status].label}
                      </span>
                      {r.status !== "ready" && <div className="mt-1">{r.message}</div>}
                      {r.warnings.map((w) => (
                        <div key={w} className="mt-1 text-amber-700">
                          {w}
                        </div>
                      ))}
                      {r.number_text && r.status === "error" && <div className="mt-1 text-slate-400">{r.file_name}</div>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {commit.isError && <Alert tone="error">{errorMessage(commit.error)}</Alert>}
        <div className="flex flex-wrap items-center gap-4 border-t border-slate-200 pt-4">
          <Button
            type="button"
            loading={commit.isPending}
            disabled={chosen.length === 0}
            onClick={() =>
              commit.mutate({
                files: files.filter((f) => selected.has(f.name)),
                choices: chosen.map((r) => ({ file_name: r.file_name, paid: paid.has(r.file_name) })),
              })
            }
          >
            Import {chosen.length} bill{chosen.length === 1 ? "" : "s"}
          </Button>
          <span className="text-sm text-slate-600">
            {rupees(total)} in all
            {newCompanies.size > 0 && <> · {newCompanies.size} new compan{newCompanies.size === 1 ? "y" : "ies"} will be added</>}
            {chosen.length > 0 && <> · {chosen.filter((r) => paid.has(r.file_name)).length} marked paid</>}
          </span>
        </div>
      </div>
    </Card>
  );
}

export function ImportPage() {
  const preview = usePreviewImport();
  const [files, setFiles] = useState<File[]>([]);
  const [ignored, setIgnored] = useState(0);
  const [round, setRound] = useState(0); // new key = fresh review after "Import another"

  const years = useMemo(
    () => [...new Set((preview.data ?? []).map((r) => r.fy).filter((y): y is number => y !== null))].sort(),
    [preview.data],
  );

  const onPick = (picked: File[], skipped: number) => {
    setFiles(picked);
    setIgnored(skipped);
    setRound((n) => n + 1);
    if (picked.length) preview.mutate(picked);
    else preview.reset();
  };

  return (
    <>
      <PageHeader
        title="Import old bills"
        description="Bring in the bills made in Excel before this app. Bill numbers and dates stay the same."
      />
      <div className="space-y-6">
        <PickFiles onPick={onPick} busy={preview.isPending} />
        {ignored > 0 && (
          <Alert tone="info">
            {ignored} other file{ignored === 1 ? " was" : "s were"} left out (only Excel files are read).
          </Alert>
        )}
        {files.length === 0 && ignored > 0 && <Alert tone="error">No Excel files in that folder.</Alert>}
        {preview.isPending && <p className="text-slate-600">Reading {files.length} files…</p>}
        {preview.isError && <Alert tone="error">{errorMessage(preview.error)}</Alert>}
        {preview.data && !preview.isPending && (
          <>
            {years.length > 0 && (
              <p className="text-[15px] text-slate-700">
                Year{years.length > 1 ? "s" : ""}: {years.map(fyLabel).join(", ")}
              </p>
            )}
            <Review
              key={round}
              files={files}
              rows={preview.data}
              onDone={() => {
                setFiles([]);
                setIgnored(0);
                preview.reset();
              }}
            />
          </>
        )}
      </div>
    </>
  );
}
