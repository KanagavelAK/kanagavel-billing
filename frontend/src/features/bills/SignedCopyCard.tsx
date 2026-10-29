import { Camera, Download, Eye, Mail, Printer, Trash2, Upload } from "lucide-react";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { Alert, Button, Card, ConfirmButton, TextAreaField, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useEmailDraft, useEmailSettings, type EmailDraft } from "../mail/api";
import {
  excelUrl,
  signedCopyUrl,
  useRemoveSignedCopy,
  useSendBillEmail,
  useUploadSignedCopy,
  type Bill,
} from "./api";

function Step({ n, title, done, children }: { n: number; title: string; done?: boolean; children: ReactNode }) {
  return (
    <li className="flex gap-4">
      <span
        className={`flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
          done ? "bg-emerald-600 text-white" : "bg-brand-100 text-brand-800"
        }`}
      >
        {done ? "✓" : n}
      </span>
      <div className="min-w-0 flex-1 pb-6">
        <h3 className="font-semibold text-slate-900">{title}</h3>
        <div className="mt-2 space-y-3 text-[15px] text-slate-700">{children}</div>
      </div>
    </li>
  );
}

function sentAt(iso: string) {
  return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function EmailForm({ bill, draft }: { bill: Bill; draft: EmailDraft }) {
  const send = useSendBillEmail();
  const [values, setValues] = useState({ ...draft, attach_signed_copy: true, attach_excel: false });
  const hasScan = !!bill.signed_copy_name;
  const set = (field: "to" | "cc" | "subject" | "body") => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [field]: e.target.value }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    send.mutate({ id: bill.id, ...values, attach_signed_copy: hasScan && values.attach_signed_copy });
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {send.isError && <Alert tone="error">{errorMessage(send.error)}</Alert>}
      {send.isSuccess && <Alert tone="success">Email sent to {send.data.to}.</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="To"
          type="email"
          value={values.to}
          onChange={set("to")}
          hint={draft.to ? undefined : "Tip: add the manager's email to the company to fill this in automatically."}
        />
        <TextField label="Cc (optional)" value={values.cc} onChange={set("cc")} hint="Separate several with commas" />
        <TextField className="sm:col-span-2" label="Subject" value={values.subject} onChange={set("subject")} />
        <TextAreaField className="sm:col-span-2" label="Message" rows={7} value={values.body} onChange={set("body")} />
      </div>
      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">Attach</legend>
        <label className={`flex items-center gap-2 ${hasScan ? "" : "text-slate-400"}`}>
          <input
            type="checkbox"
            className="size-4"
            disabled={!hasScan}
            checked={hasScan && values.attach_signed_copy}
            onChange={(e) => setValues((v) => ({ ...v, attach_signed_copy: e.target.checked }))}
          />
          Signed copy {hasScan ? `(${bill.signed_copy_name})` : "(upload it first)"}
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="size-4"
            checked={values.attach_excel}
            onChange={(e) => setValues((v) => ({ ...v, attach_excel: e.target.checked }))}
          />
          Excel file (not signed)
        </label>
      </fieldset>
      <Button type="submit" loading={send.isPending}>
        <Mail className="size-4" aria-hidden /> Send email
      </Button>
    </form>
  );
}

export function SignedCopyCard({ bill }: { bill: Bill }) {
  const upload = useUploadSignedCopy();
  const remove = useRemoveSignedCopy();
  const emailSettings = useEmailSettings();
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const hasScan = !!bill.signed_copy_name;
  const emailReady = !!emailSettings.data?.configured;
  const draft = useEmailDraft(bill.id, emailReady);
  const cancelled = bill.status === "cancelled";

  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) upload.mutate({ id: bill.id, file });
    e.target.value = "";
  };

  return (
    <Card title="Signed copy & email" className="mt-6">
      <ol>
        <Step n={1} title="Print and sign" done={hasScan}>
          <p>Download the Excel file, print it, sign it by hand and scan it.</p>
          <a href={excelUrl(bill.id)} download className="inline-flex items-center gap-1.5 font-medium text-brand-700 hover:underline">
            <Printer className="size-4" aria-hidden /> <Download className="size-4" aria-hidden /> Download Excel to print
          </a>
        </Step>

        <Step n={2} title="Upload the signed copy" done={hasScan}>
          {upload.isError && <Alert tone="error">{errorMessage(upload.error)}</Alert>}
          {remove.isError && <Alert tone="error">{errorMessage(remove.error)}</Alert>}
          {hasScan ? (
            <div className="space-y-2">
              <p>
                Saved as <code className="rounded bg-slate-100 px-1.5 py-0.5 text-sm">{bill.signed_copy_location}</code>
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <a href={signedCopyUrl(bill.id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 font-medium text-brand-700 hover:bg-brand-50">
                  <Eye className="size-4" aria-hidden /> View
                </a>
                <Button type="button" variant="ghost" className="px-2 py-1.5" loading={upload.isPending} onClick={() => fileInput.current?.click()}>
                  <Upload className="size-4" aria-hidden /> Replace
                </Button>
                <ConfirmButton
                  small
                  label={<><Trash2 className="size-4" aria-hidden /> Remove</>}
                  question="Remove the signed copy?"
                  confirmLabel="Yes"
                  pending={remove.isPending}
                  onConfirm={() => remove.mutate(bill.id)}
                />
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-3">
              <Button type="button" loading={upload.isPending} onClick={() => fileInput.current?.click()} disabled={cancelled}>
                <Upload className="size-4" aria-hidden /> Choose the scanned file…
              </Button>
              <Button type="button" variant="secondary" onClick={() => cameraInput.current?.click()} disabled={cancelled} className="sm:hidden">
                <Camera className="size-4" aria-hidden /> Take a photo
              </Button>
              <p className="w-full text-sm text-slate-500">PDF, JPG or PNG, up to 15 MB.</p>
            </div>
          )}
          <input ref={fileInput} type="file" accept=".pdf,.jpg,.jpeg,.png" className="hidden" onChange={onFile} />
          <input ref={cameraInput} type="file" accept="image/*" capture="environment" className="hidden" onChange={onFile} />
        </Step>

        <Step n={3} title="Email it to the company" done={bill.emails.length > 0}>
          {bill.emails.length > 0 && (
            <ul className="space-y-1 text-sm">
              {bill.emails.map((e) => (
                <li key={e.id} className="rounded bg-emerald-50 px-3 py-1.5 text-emerald-900">
                  Sent {sentAt(e.sent_at)} to <strong>{e.to}</strong>
                  {e.cc && <> (cc {e.cc})</>}: {e.attachments}
                </li>
              ))}
            </ul>
          )}
          {cancelled ? (
            <p>This bill is cancelled.</p>
          ) : !emailSettings.data ? null : !emailReady ? (
            <Alert tone="info">
              Gmail isn't set up yet.{" "}
              <Link to="/settings/email" className="font-medium underline">
                Set it up in Settings → Email
              </Link>{" "}
              (one time), then come back here.
            </Alert>
          ) : draft.data ? (
            <EmailForm bill={bill} draft={draft.data} />
          ) : (
            <p className="text-slate-500">Loading…</p>
          )}
        </Step>
      </ol>
    </Card>
  );
}
