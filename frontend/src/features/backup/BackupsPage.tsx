import { Archive, Download, FolderInput, History, RotateCcw, ShieldCheck } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";

import { Alert, Button, Card, FullPageSpinner, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { backupUrl, useBackUpNow, useBackups, useRestoreBackup, useUploadBackup, type Backup } from "./api";

function when(iso: string) {
  return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function megabytes(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function RestoreForm({ backup, onCancel }: { backup: Backup; onCancel: () => void }) {
  const restore = useRestoreBackup();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    restore.mutate(
      { name: backup.name, password },
      { onSuccess: (r) => navigate("/login", { replace: true, state: { notice: r.message } }) },
    );
  };

  return (
    <form onSubmit={submit} className="mt-3 space-y-3 rounded-lg border border-red-200 bg-red-50 p-4">
      <p className="text-[15px] text-red-900">
        Everything in the app — bills, companies, payments, purchase bills, settings and the bill files — will go
        back to how it was on <strong>{when(backup.created_at)}</strong>. Anything added after that is replaced.
      </p>
      <p className="flex items-start gap-2 text-sm text-red-900">
        <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
        A backup of how things are right now is made first, so you can undo this by restoring it.
      </p>
      {restore.isError && <Alert tone="error">{errorMessage(restore.error)}</Alert>}
      <TextField
        label="Your password, to confirm"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="max-w-sm"
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="danger" loading={restore.isPending} disabled={!password}>
          <RotateCcw className="size-4" aria-hidden /> Restore this backup
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      {restore.isPending && <p className="text-sm text-red-900">Restoring… this can take a minute. Don't close the page.</p>}
    </form>
  );
}

function BackupRow({
  backup,
  restoring,
  onRestore,
  onCancel,
}: {
  backup: Backup;
  restoring: boolean;
  onRestore: () => void;
  onCancel: () => void;
}) {
  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <div className="min-w-0 flex-1">
          <p className="font-medium text-slate-900">{when(backup.created_at)}</p>
          <p className="text-sm text-slate-600">
            {backup.kind} · {backup.bills} sales bills · {backup.purchases} purchase bills · {backup.files} files ·{" "}
            {megabytes(backup.size)}
          </p>
        </div>
        <a
          href={backupUrl(backup.name)}
          download
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-50"
          title="Save a copy, e.g. to a pen drive"
        >
          <Download className="size-4" aria-hidden /> Download
        </a>
        {!restoring && (
          <button
            type="button"
            onClick={onRestore}
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50"
          >
            <History className="size-4" aria-hidden /> Restore…
          </button>
        )}
      </div>
      {restoring && <RestoreForm backup={backup} onCancel={onCancel} />}
    </li>
  );
}

export function BackupsSettings() {
  const backups = useBackups();
  const backUp = useBackUpNow();
  const upload = useUploadBackup();
  const fileInput = useRef<HTMLInputElement>(null);
  const [restoring, setRestoring] = useState<string>();

  if (backups.isPending) return <FullPageSpinner />;
  if (backups.isError) return <Alert tone="error">{errorMessage(backups.error)}</Alert>;
  const { folder, keep, automatic, backups: list } = backups.data;
  const latest = list[0];

  return (
    <div className="space-y-6">
      <Card
        title="Backups"
        description={
          <>
            Each backup is one file with everything: the database and all bill files and scans. Saved in{" "}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-sm break-all">{folder}</code>
          </>
        }
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <Button type="button" loading={backUp.isPending} onClick={() => backUp.mutate()}>
              <Archive className="size-4" aria-hidden /> Back up now
            </Button>
            <p className="text-[15px] text-slate-600">
              {latest ? (
                <>
                  Last backup: <strong className="text-slate-900">{when(latest.created_at)}</strong>
                </>
              ) : (
                "No backup yet."
              )}
            </p>
          </div>
          {backUp.isSuccess && <Alert tone="success">Backed up: {backUp.data.name}</Alert>}
          {backUp.isError && <Alert tone="error">{errorMessage(backUp.error)}</Alert>}
          <ul className="list-inside list-disc space-y-1 text-sm text-slate-600">
            {automatic && <li>The app also backs up by itself once a day while it's running.</li>}
            <li>The newest {keep} backups are kept; older ones are deleted.</li>
            <li>For extra safety, now and then copy a backup to a pen drive (Download) or set a second drive in .env.</li>
          </ul>
        </div>
      </Card>

      <Card title="Saved backups" description="Newest first. Restore puts the whole app back to that moment.">
        {list.length === 0 ? (
          <p className="text-[15px] text-slate-600">None yet — use "Back up now" above.</p>
        ) : (
          <ul className="-mx-1 divide-y divide-slate-100 rounded-lg border border-slate-200">
            {list.map((b) => (
              <BackupRow
                key={b.name}
                backup={b}
                restoring={restoring === b.name}
                onRestore={() => setRestoring(b.name)}
                onCancel={() => setRestoring(undefined)}
              />
            ))}
          </ul>
        )}
      </Card>

      <Card
        title="Backup from another computer"
        description="Moving to a new PC: download a backup on the old one, then add it here and restore it."
      >
        <div className="space-y-3">
          <Button type="button" variant="secondary" loading={upload.isPending} onClick={() => fileInput.current?.click()}>
            <FolderInput className="size-4" aria-hidden /> Add a backup file…
          </Button>
          <input
            ref={fileInput}
            type="file"
            accept=".zip"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload.mutate(file);
              e.target.value = "";
            }}
          />
          {upload.isSuccess && (
            <Alert tone="success">
              Added the backup from {when(upload.data.created_at)}. Restore it from the list above.
            </Alert>
          )}
          {upload.isError && <Alert tone="error">{errorMessage(upload.error)}</Alert>}
        </div>
      </Card>
    </div>
  );
}
