import { CircleCheck } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Card } from "../../components/ui";
import { useBusiness } from "../business/api";

const TILES = ["Unpaid bills", "Overdue bills", "This month's sales", "GST to pay"];

const NEXT_STEPS = [
  { done: true, text: "Login and business details are set up" },
  { done: false, text: "Add companies, suppliers and materials" },
  { done: false, text: "Create sales bills (Excel files in the year folders)" },
  { done: false, text: "Payments, reminders on the 15th, and these dashboard figures" },
];

export function DashboardPage() {
  const business = useBusiness();

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={business.data ? business.data.name : "Your business at a glance"}
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {TILES.map((label) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-medium text-slate-600">{label}</p>
            <p className="mt-2 text-2xl font-semibold text-slate-300">—</p>
            <p className="mt-1 text-xs text-slate-500">Shown once bills are added</p>
          </div>
        ))}
      </div>

      <Card title="Getting started" className="mt-6">
        <ul className="space-y-3">
          {NEXT_STEPS.map(({ done, text }) => (
            <li key={text} className="flex items-start gap-3 text-[15px]">
              <CircleCheck
                className={`mt-0.5 size-5 shrink-0 ${done ? "text-emerald-600" : "text-slate-300"}`}
                aria-hidden
              />
              <span className={done ? "text-slate-900" : "text-slate-600"}>{text}</span>
            </li>
          ))}
        </ul>
        <p className="mt-5 text-sm text-slate-600">
          Business details can be changed any time in{" "}
          <Link to="/settings" className="font-medium text-brand-700 hover:underline">
            Settings
          </Link>
          .
        </p>
      </Card>
    </>
  );
}
