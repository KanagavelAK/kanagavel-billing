import { ExternalLink, Send } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, ConfirmButton, FullPageSpinner, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import {
  useEmailSettings,
  useRemoveEmailSettings,
  useSaveEmailSettings,
  useSendTestEmail,
  type EmailSettings,
} from "./api";

function HowToGetAppPassword() {
  return (
    <details className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-[15px] text-slate-700">
      <summary className="cursor-pointer font-medium text-slate-900">
        How to create a Gmail App Password (one time, about 2 minutes)
      </summary>
      <ol className="mt-3 list-decimal space-y-2 pl-5">
        <li>
          Open{" "}
          <a
            href="https://myaccount.google.com/security"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-medium text-brand-700 underline"
          >
            myaccount.google.com/security <ExternalLink className="size-3.5" />
          </a>{" "}
          and sign in with the Gmail account you send emails from (a normal Gmail is fine).
        </li>
        <li>
          Turn on <strong>2-Step Verification</strong> if it isn't on yet (Google needs it for App
          Passwords).
        </li>
        <li>
          Search for <strong>"App passwords"</strong> at the top of the Google account page and
          open it.
        </li>
        <li>
          Type a name such as <strong>Kanagavel Billing</strong> and click <strong>Create</strong>.
        </li>
        <li>
          Google shows a 16-letter password (like <code className="rounded bg-white px-1">abcd efgh ijkl mnop</code>).
          Copy it into the <strong>App Password</strong> box below. The spaces don't matter.
        </li>
      </ol>
      <p className="mt-3 text-sm text-slate-600">
        This password only lets the app send email. It can be removed any time from the same
        Google page, without changing the normal Gmail password.
      </p>
    </details>
  );
}

function GmailForm({ current }: { current: EmailSettings }) {
  const save = useSaveEmailSettings();
  const [gmail, setGmail] = useState(current.gmail_address);
  const [password, setPassword] = useState("");
  const [fromName, setFromName] = useState(current.from_name);
  const fromApp = current.source === "app";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(
      { gmail_address: gmail, app_password: password, from_name: fromName },
      { onSuccess: () => setPassword("") },
    );
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
      {save.isSuccess && <Alert tone="success">Saved. Send a test email to check it works.</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Gmail address"
          hint="Your normal Gmail account. Emails to companies are sent from this address."
          type="email"
          autoComplete="off"
          placeholder="name@gmail.com"
          value={gmail}
          onChange={(e) => setGmail(e.target.value)}
        />
        <TextField
          label="App Password"
          type="password"
          autoComplete="new-password"
          placeholder={fromApp && current.has_password ? "Saved (type to change)" : "16 letters from Google"}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <TextField
          className="sm:col-span-2"
          label="Sender name"
          hint="Shown as the sender in the company's inbox. Empty = the business name."
          value={fromName}
          onChange={(e) => setFromName(e.target.value)}
        />
      </div>
      <Button type="submit" loading={save.isPending} disabled={!gmail.trim()}>
        Save Gmail account
      </Button>
    </form>
  );
}

export function EmailSettingsSection() {
  const settings = useEmailSettings();
  const test = useSendTestEmail();
  const remove = useRemoveEmailSettings();

  if (settings.isPending) return <FullPageSpinner />;
  if (settings.isError) return <Alert tone="error">{errorMessage(settings.error)}</Alert>;
  const current = settings.data;

  return (
    <div className="space-y-6">
      <Card
        title="Sending email (Gmail)"
        description="Used to email signed bills to companies and to send password reset links."
      >
        <div className="space-y-5">
          {current.configured ? (
            <Alert tone="success">
              Connected: emails are sent from <strong>{current.gmail_address}</strong>
              {current.source === "env" && " (from the .env settings file)"}.
            </Alert>
          ) : (
            <Alert tone="info">Not connected yet. Add the Gmail account below.</Alert>
          )}
          <HowToGetAppPassword />
          <GmailForm current={current} />
        </div>
      </Card>

      {current.configured && (
        <Card title="Check it works" description="Sends a test email to your recovery email.">
          <div className="space-y-3">
            {test.isSuccess && <Alert tone="success">{test.data.message}</Alert>}
            {test.isError && <Alert tone="error">{errorMessage(test.error)}</Alert>}
            <div className="flex flex-wrap items-center gap-3">
              <Button type="button" variant="secondary" loading={test.isPending} onClick={() => test.mutate()}>
                <Send className="size-4" aria-hidden /> Send test email
              </Button>
              {current.source === "app" && (
                <ConfirmButton
                  label="Disconnect Gmail"
                  question="Remove the saved Gmail account?"
                  confirmLabel="Yes, remove"
                  pending={remove.isPending}
                  onConfirm={() => remove.mutate()}
                />
              )}
            </div>
          </div>
        </Card>
      )}
    </div>
  );
}
