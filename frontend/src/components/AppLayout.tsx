import {
  Building2,
  ChartColumn,
  FileText,
  Landmark,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Settings,
  ShoppingCart,
  Truck,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router";

import { useLogout, useMe } from "../features/auth/api";
import { useEmailSettings } from "../features/mail/api";
import { usePaymentSummary } from "../features/payments/api";
import { BrandMark } from "./ui";

type NavItem = { to: string; label: string; icon: LucideIcon; ready: boolean };

// Items are switched on as each build step lands (see docs/PLAN.md).
const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, ready: true },
  { to: "/bills", label: "Sales bills", icon: FileText, ready: true },
  { to: "/companies", label: "Companies", icon: Building2, ready: true },
  { to: "/payments", label: "Payments", icon: Wallet, ready: true },
  { to: "/purchases", label: "Purchase bills", icon: ShoppingCart, ready: false },
  { to: "/suppliers", label: "Suppliers", icon: Truck, ready: true },
  { to: "/gst", label: "GST", icon: Landmark, ready: false },
  { to: "/reports", label: "Reports", icon: ChartColumn, ready: false },
  { to: "/gmail", label: "Gmail", icon: Mail, ready: true },
  { to: "/settings", label: "Settings", icon: Settings, ready: true },
];

function NavLinks({ onNavigate }: { onNavigate: () => void }) {
  // Red count next to Payments: bills past their 15th that are still unpaid.
  const dueCount = usePaymentSummary().data?.due_count ?? 0;
  // "Set up" next to Gmail until an account is connected.
  const gmailMissing = useEmailSettings().data?.configured === false;
  return (
    <nav className="flex-1 space-y-0.5 px-3 py-4" aria-label="Main">
      {NAV.map(({ to, label, icon: Icon, ready }) =>
        ready ? (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-medium transition-colors ${
                isActive
                  ? "bg-brand-700 text-white"
                  : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
              }`
            }
          >
            <Icon className="size-5 shrink-0" aria-hidden />
            {label}
            {to === "/payments" && dueCount > 0 && (
              <span
                className="ml-auto rounded-full bg-red-600 px-2 py-0.5 text-xs font-bold text-white"
                title={`${dueCount} bill${dueCount === 1 ? "" : "s"} due for payment`}
              >
                {dueCount}
              </span>
            )}
            {to === "/gmail" && gmailMissing && (
              <span className="ml-auto rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800">
                Set up
              </span>
            )}
          </NavLink>
        ) : (
          <span
            key={to}
            className="flex cursor-default items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-medium text-slate-400"
            title="Coming in a later step"
          >
            <Icon className="size-5 shrink-0" aria-hidden />
            {label}
            <span className="ml-auto rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              Soon
            </span>
          </span>
        ),
      )}
    </nav>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();

  const onLogout = () =>
    logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });

  const sidebar = (
    <div className="flex h-full flex-col bg-white">
      <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-4">
        <BrandMark className="size-9 text-base" />
        <span className="text-[17px] font-semibold text-slate-900">Kanagavel Billing</span>
      </div>
      <NavLinks onNavigate={() => setOpen(false)} />
      <div className="border-t border-slate-200 p-3">
        <div className="px-3 pb-2 text-sm text-slate-500">
          Logged in as <span className="font-medium text-slate-700">{me.data?.username}</span>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-medium text-slate-700 hover:bg-slate-100"
        >
          <LogOut className="size-5" aria-hidden /> Log out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 md:block">{sidebar}</aside>

      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="relative h-full w-72 shadow-xl">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="absolute top-4 right-3 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              aria-label="Close menu"
            >
              <X className="size-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 md:hidden">
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="rounded-md p-1.5 text-slate-700 hover:bg-slate-100"
            aria-label="Open menu"
          >
            <Menu className="size-6" />
          </button>
          <BrandMark className="size-8 text-sm" />
          <span className="font-semibold text-slate-900">Kanagavel Billing</span>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6 lg:py-8">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {description && <p className="mt-1 text-[15px] text-slate-600">{description}</p>}
      </div>
      {action}
    </div>
  );
}
