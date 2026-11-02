import { Check, Pencil, Plus, Search, Trash2, Upload, X } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";

import { Alert, Button, Card, ConfirmButton, FullPageSpinner, TextAreaField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import {
  useAddMaterial,
  useDeleteMaterial,
  useImportFile,
  useImportText,
  useMaterials,
  useUpdateMaterial,
  type ImportResult,
  type Material,
  type MaterialInput,
} from "./api";

const INPUT =
  "block w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40";

const EMPTY: MaterialInput = { name: "", hsn_sac: "", unit: "" };

function importSummary(result: ImportResult) {
  const added = `Added ${result.added} new material${result.added === 1 ? "" : "s"}.`;
  if (!result.already_there) return added;
  const verb = result.already_there === 1 ? "was" : "were";
  return `${added} ${result.already_there} ${verb} already in the list.`;
}

function MaterialRowEditor({
  initial,
  onSave,
  onCancel,
  pending,
}: {
  initial: MaterialInput;
  onSave: (values: MaterialInput) => void;
  onCancel?: () => void;
  pending: boolean;
}) {
  const [values, setValues] = useState(initial);
  const set = (field: keyof MaterialInput) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setValues((v) => ({ ...v, [field]: e.target.value }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (values.name.trim()) onSave(values);
  };
  return (
    <form onSubmit={submit} className="grid grid-cols-[1fr_7rem_6rem_auto] items-center gap-2">
      <input className={INPUT} aria-label="Material name" placeholder="Material name" value={values.name} onChange={set("name")} autoFocus={!!onCancel} />
      <input className={INPUT} aria-label="HSN/SAC code" placeholder="HSN/SAC" inputMode="numeric" maxLength={4} pattern="[0-9]{4}" title="4 digits, or leave it empty" value={values.hsn_sac} onChange={set("hsn_sac")} />
      <input className={INPUT} aria-label="Unit" placeholder="Unit" value={values.unit} onChange={set("unit")} />
      <div className="flex gap-1">
        <Button type="submit" className="px-2.5 py-1.5 text-sm" loading={pending} disabled={!values.name.trim()}>
          {onCancel ? <Check className="size-4" aria-label="Save" /> : <><Plus className="size-4" aria-hidden /> Add</>}
        </Button>
        {onCancel && (
          <Button type="button" variant="ghost" className="px-2.5 py-1.5 text-sm" onClick={onCancel}>
            <X className="size-4" aria-label="Cancel" />
          </Button>
        )}
      </div>
    </form>
  );
}

function MaterialRow({ material }: { material: Material }) {
  const [editing, setEditing] = useState(false);
  const update = useUpdateMaterial();
  const remove = useDeleteMaterial();
  const error = update.error ?? remove.error;

  if (editing) {
    return (
      <li className="px-4 py-2">
        <MaterialRowEditor
          initial={material}
          pending={update.isPending}
          onCancel={() => setEditing(false)}
          onSave={(v) => update.mutate({ ...material, ...v }, { onSuccess: () => setEditing(false) })}
        />
        {error && <p className="mt-1 text-sm text-red-600">{errorMessage(error)}</p>}
      </li>
    );
  }
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5">
      <span className="min-w-0 flex-1 font-medium text-slate-900">{material.name}</span>
      <span className="w-28 text-sm text-slate-600">{material.hsn_sac || "—"}</span>
      <span className="w-20 text-sm text-slate-600">{material.unit || "—"}</span>
      <span className="flex items-center gap-1">
        <Button type="button" variant="ghost" className="px-2.5 py-1.5 text-sm" onClick={() => setEditing(true)}>
          <Pencil className="size-4" aria-hidden /> Edit
        </Button>
        <ConfirmButton
          small
          label={<><Trash2 className="size-4" aria-hidden /> Delete</>}
          question="Delete?"
          confirmLabel="Yes"
          pending={remove.isPending}
          onConfirm={() => remove.mutate(material.id)}
        />
      </span>
      {error && <p className="w-full text-sm text-red-600">{errorMessage(error)}</p>}
    </li>
  );
}

function ImportCard() {
  const [text, setText] = useState("");
  const importText = useImportText();
  const importFile = useImportFile();
  const fileInput = useRef<HTMLInputElement>(null);
  const last = importFile.isSuccess || importFile.isError ? importFile : importText;

  return (
    <Card
      title="Import a list"
      description="Paste names (one per line), or choose an Excel (.xlsx), CSV or text file. In Excel and CSV files, the 2nd and 3rd columns can hold the HSN/SAC code (4 digits) and the unit. Names already in the list are skipped."
    >
      <div className="space-y-4">
        {last.isSuccess && <Alert tone="success">{importSummary(last.data)}</Alert>}
        {last.isError && <Alert tone="error">{errorMessage(last.error)}</Alert>}
        <TextAreaField
          label="Paste names"
          rows={5}
          placeholder={"Ratchet\nRod\nRoller bearing"}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            loading={importText.isPending}
            disabled={!text.trim()}
            onClick={() => {
              importFile.reset();
              importText.mutate(text, { onSuccess: () => setText("") });
            }}
          >
            Import pasted names
          </Button>
          <span className="text-sm text-slate-500">or</span>
          <input
            ref={fileInput}
            type="file"
            accept=".xlsx,.csv,.txt"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                importText.reset();
                importFile.mutate(file);
              }
              e.target.value = "";
            }}
          />
          <Button
            type="button"
            variant="secondary"
            loading={importFile.isPending}
            onClick={() => fileInput.current?.click()}
          >
            <Upload className="size-4" aria-hidden /> Choose a file…
          </Button>
        </div>
      </div>
    </Card>
  );
}

export function MaterialsSettings() {
  const materials = useMaterials();
  const add = useAddMaterial();
  const [search, setSearch] = useState("");
  const [addKey, setAddKey] = useState(0);

  if (materials.isPending) return <FullPageSpinner />;
  if (materials.isError) return <Alert tone="error">{errorMessage(materials.error)}</Alert>;

  const all = materials.data;
  const term = search.trim().toLowerCase();
  const shown = term ? all.filter((m) => m.name.toLowerCase().includes(term)) : all;

  return (
    <div className="space-y-6">
      <Card
        title="Materials"
        description="These names are suggested while typing items on a bill (type “r” and see “Ratchet”, “Rod”…). HSN/SAC and unit are optional; when filled, they are added to the bill line too."
      >
        <div className="space-y-4">
          <div>
            <p className="mb-1.5 text-sm font-medium text-slate-700">Add a material</p>
            <MaterialRowEditor
              key={addKey}
              initial={EMPTY}
              pending={add.isPending}
              onSave={(v) => add.mutate(v, { onSuccess: () => setAddKey((k) => k + 1) })}
            />
            {add.isError && <p className="mt-1 text-sm text-red-600">{errorMessage(add.error)}</p>}
          </div>

          {all.length === 0 ? (
            <p className="rounded-lg border border-dashed border-slate-300 px-4 py-8 text-center text-[15px] text-slate-600">
              No materials yet. When you have the names, add them above or import the whole list below.
            </p>
          ) : (
            <div>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-3">
                <div className="relative w-full max-w-xs">
                  <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-slate-400" aria-hidden />
                  <input
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search materials"
                    aria-label="Search materials"
                    className="block w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40"
                  />
                </div>
                <span className="text-sm text-slate-500">
                  {shown.length === all.length ? `${all.length} materials` : `${shown.length} of ${all.length}`}
                </span>
              </div>
              <ul className="max-h-[28rem] divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                {shown.map((m) => (
                  <MaterialRow key={m.id} material={m} />
                ))}
              </ul>
            </div>
          )}
        </div>
      </Card>
      <ImportCard />
    </div>
  );
}
