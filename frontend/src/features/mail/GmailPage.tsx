import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Card } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useParties } from "../parties/api";
import { useSentEmails } from "./api";
import { EmailSettingsSection } from "./EmailSettingsSection";

function sentAt(iso: string) {
  return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function HowBillsAreSent() {
  const companies = useParties("companies");
  const missing = (companies.data ?? []).filter((c) => !c.email);
  return (
    <Card title="How bills are emailed" description="Each bill goes to its own company.">
      <ol className="list-decimal space-y-2 pl-5 text-[15px] text-slate-700">
        <li>
          Every company has its own <strong>Manager's email</strong> (Companies → open the
          company).
        </li>
        <li>
          Open a bill, upload the <strong>signed scan</strong>, and press <strong>Send</strong>.
          The email is filled in with that bill's company manager.
        </li>
        <li>
          You can change the address or add more before sending (separate them with commas), for
          example an accounts email in <strong>Cc</strong>.
        </li>
      </ol>
      {missing.length > 0 && (
        <div className="mt-4">
          <Alert tone="info">
            {missing.length === 1 ? "This company has" : "These companies have"} no manager email
            yet:{" "}
            {missing.map((c, i) => (
              <span key={c.id}>
                {i > 0 && ", "}
                <Link to={`/companies/${c.id}`} className="font-medium underline">
                  {c.name}
                </Link>
              </span>
            ))}
            .
          </Alert>
        </div>
      )}
    </Card>
  );
}

function SentEmails() {
  const sent = useSentEmails();
  return (
    <Card title="Sent bills" description="Bills emailed from this app, newest first.">
      {sent.isError ? (
        <Alert tone="error">{errorMessage(sent.error)}</Alert>
      ) : sent.isPending ? (
        <p className="text-slate-500">Loading…</p>
      ) : sent.data.length === 0 ? (
        <p className="text-[15px] text-slate-600">No bills emailed yet.</p>
      ) : (
        <div className="-mx-5 overflow-x-auto sm:-mx-6">
          <table className="w-full text-left text-[15px]">
            <thead className="border-b border-slate-200 text-sm text-slate-500">
              <tr>
                <th className="px-5 py-2 font-medium sm:px-6">Sent</th>
                <th className="px-3 py-2 font-medium">Bill</th>
                <th className="px-3 py-2 font-medium">Company</th>
                <th className="px-5 py-2 font-medium sm:px-6">Sent to</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sent.data.map((e) => (
                <tr key={e.id}>
                  <td className="px-5 py-2.5 whitespace-nowrap text-slate-600 sm:px-6">
                    {sentAt(e.sent_at)}
                  </td>
                  <td className="px-3 py-2.5">
                    <Link to={`/bills/${e.bill_id}`} className="font-medium text-brand-700 underline">
                      {e.bill_number}
                    </Link>
                    <span className="text-sm text-slate-500"> ({e.fy})</span>
                  </td>
                  <td className="px-3 py-2.5">{e.company_name}</td>
                  <td className="px-5 py-2.5 sm:px-6">
                    {e.to}
                    {e.cc && <div className="text-sm text-slate-500">cc {e.cc}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function GmailPage() {
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader
        title="Gmail"
        description="Signed bills are sent from your Gmail to each company's manager."
      />
      <div className="space-y-6">
        <EmailSettingsSection />
        <HowBillsAreSent />
        <SentEmails />
      </div>
    </div>
  );
}
