import { Plus, Search } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, buttonClasses, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useParties, type Party, type PartyKind } from "./api";
import { PARTY_KINDS } from "./kinds";

function matches(party: Party, search: string) {
  const text = [party.name, party.address3, party.state_name, party.gstin, party.contact_name]
    .join(" ")
    .toLowerCase();
  return search
    .toLowerCase()
    .split(/\s+/)
    .every((word) => text.includes(word));
}

export function PartyListPage({ kind }: { kind: PartyKind }) {
  const text = PARTY_KINDS[kind];
  const parties = useParties(kind);
  const navigate = useNavigate();
  const message = (useLocation().state as { message?: string } | null)?.message;
  const [search, setSearch] = useState("");

  const all = parties.data ?? [];
  const shown = search.trim() ? all.filter((p) => matches(p, search.trim())) : all;
  const open = (p: Party) => navigate(`${text.path}/${p.id}`);

  return (
    <>
      <PageHeader
        title={text.title}
        description={text.description}
        action={
          <Link to={`${text.path}/new`} className={buttonClasses("primary")}>
            <Plus className="size-4" aria-hidden /> {text.addLabel}
          </Link>
        }
      />

      {message && (
        <div className="mb-4">
          <Alert tone="success">{message}</Alert>
        </div>
      )}

      {parties.isPending ? (
        <FullPageSpinner />
      ) : parties.isError ? (
        <Alert tone="error">{errorMessage(parties.error)}</Alert>
      ) : all.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
          <p className="text-[15px] text-slate-600">{text.empty}</p>
          <Link to={`${text.path}/new`} className={buttonClasses("primary", "mt-4")}>
            <Plus className="size-4" aria-hidden /> {text.addLabel}
          </Link>
        </div>
      ) : (
        <>
          <div className="relative mb-4 max-w-md">
            <Search className="pointer-events-none absolute top-3 left-3 size-4.5 text-slate-400" aria-hidden />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name, city, GSTIN…"
              aria-label={`Search ${text.title.toLowerCase()}`}
              className="block w-full rounded-lg border border-slate-300 bg-white py-2.5 pr-3 pl-10 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40"
            />
          </div>
          <p className="mb-2 text-sm text-slate-500">
            {shown.length === all.length ? `${all.length} in total` : `${shown.length} of ${all.length}`}
          </p>

          {/* Table on wider screens */}
          <div className="hidden overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm sm:block">
            <table className="w-full text-left text-[15px]">
              <thead className="bg-slate-50 text-sm text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Name</th>
                  <th className="px-4 py-3 font-medium">State</th>
                  <th className="px-4 py-3 font-medium">GSTIN</th>
                  <th className="px-4 py-3 font-medium">{text.contactLabel}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {shown.map((p) => (
                  <tr key={p.id} onClick={() => open(p)} className="cursor-pointer hover:bg-brand-50/60">
                    <td className="px-4 py-3">
                      <Link
                        to={`${text.path}/${p.id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="font-medium text-slate-900 hover:text-brand-700 hover:underline"
                      >
                        {p.name}
                      </Link>
                      {p.address3 && <div className="text-sm text-slate-500">{p.address3}</div>}
                    </td>
                    <td className="px-4 py-3 text-slate-700">{p.state_name}</td>
                    <td className="px-4 py-3 font-mono text-sm text-slate-700">{p.gstin || "—"}</td>
                    <td className="px-4 py-3 text-slate-700">
                      {p.contact_name || "—"}
                      {p.email && <div className="text-sm text-slate-500">{p.email}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Cards on phones */}
          <ul className="space-y-3 sm:hidden">
            {shown.map((p) => (
              <li key={p.id}>
                <Link
                  to={`${text.path}/${p.id}`}
                  className="block rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <p className="font-medium text-slate-900">{p.name}</p>
                  <p className="text-sm text-slate-600">
                    {[p.address3, p.state_name].filter(Boolean).join(" · ")}
                  </p>
                  {p.gstin && <p className="mt-1 font-mono text-sm text-slate-600">{p.gstin}</p>}
                </Link>
              </li>
            ))}
          </ul>

          {shown.length === 0 && <p className="text-[15px] text-slate-600">Nothing matches “{search}”.</p>}
        </>
      )}
    </>
  );
}
