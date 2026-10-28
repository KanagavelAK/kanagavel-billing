import { CircleCheck } from "lucide-react";
import { Link } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Card } from "../../components/ui";
import { useBillStats } from "../bills/api";
import { apiPaise, rupees } from "../bills/calc";
import { useBusiness } from "../business/api";
import { useMaterials } from "../materials/api";
import { useParties } from "../parties/api";

function Tile({ label, value, note }: { label: string; value?: string; note: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-slate-600">{label}</p>
      <p className={`mt-2 text-2xl font-semibold ${value ? "text-slate-900" : "text-slate-300"}`}>
        {value ?? "—"}
      </p>
      <p className="mt-1 text-xs text-slate-500">{note}</p>
    </div>
  );
}

export function DashboardPage() {
  const business = useBusiness();
  const companies = useParties("companies");
  const suppliers = useParties("suppliers");
  const materials = useMaterials();
  const stats = useBillStats();

  const steps = [
    { done: true, text: "Login and business details are set up" },
    { done: !!companies.data?.length, text: "Add the companies you bill", to: "/companies" },
    { done: !!suppliers.data?.length, text: "Add your suppliers", to: "/suppliers" },
    {
      done: !!materials.data?.length,
      text: "Add the material names (for suggestions while typing bills)",
      to: "/settings/materials",
    },
    { done: !!stats.data?.month_count, text: "Create your first sales bill", to: "/bills/new" },
  ];

  return (
    <>
      <PageHeader
        title="Dashboard"
        description={business.data ? business.data.name : "Your business at a glance"}
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile
          label="This month's sales"
          value={stats.data ? `₹${rupees(apiPaise(stats.data.month_total))}` : undefined}
          note={
            stats.data
              ? `${stats.data.month_count} bill${stats.data.month_count === 1 ? "" : "s"} in ${stats.data.month_label}`
              : "Loading…"
          }
        />
        <Tile label="Unpaid bills" note="Coming with payments (next step)" />
        <Tile label="Overdue bills" note="Coming with payments (next step)" />
        <Tile label="GST to pay" note="Coming with the GST step" />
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
