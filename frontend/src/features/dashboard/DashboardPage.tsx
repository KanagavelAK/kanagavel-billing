import { CircleCheck } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Card } from "../../components/ui";
import { useBusiness } from "../business/api";
import { useMaterials } from "../materials/api";
import { useParties } from "../parties/api";

const TILES = ["Unpaid bills", "Overdue bills", "This month's sales", "GST to pay"];

export function DashboardPage() {
  const business = useBusiness();
  const companies = useParties("companies");
  const suppliers = useParties("suppliers");
  const materials = useMaterials();

  const steps = [
    { done: true, text: "Login and business details are set up" },
    { done: !!companies.data?.length, text: "Add the companies you bill", to: "/companies" },
    { done: !!suppliers.data?.length, text: "Add your suppliers", to: "/suppliers" },
    {
      done: !!materials.data?.length,
      text: "Add the material names (for suggestions while typing bills)",
      to: "/settings/materials",
    },
    { done: false, text: "Create sales bills (Excel files in the year folders) — coming next" },
  ];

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
          {steps.map(({ done, text, to }) => (
            <li key={text} className="flex items-start gap-3 text-[15px]">
              <CircleCheck
                className={`mt-0.5 size-5 shrink-0 ${done ? "text-emerald-600" : "text-slate-300"}`}
                aria-hidden
              />
              {to && !done ? (
                <Link to={to} className="font-medium text-brand-700 hover:underline">
                  {text}
                </Link>
              ) : (
                <span className={done ? "text-slate-900" : "text-slate-600"}>{text}</span>
              )}
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
