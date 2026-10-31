import {
  Building2,
  ChartColumn,
  FileText,
  Landmark,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  Plus,
  Settings,
  ShoppingCart,
  Truck,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { useLogout, useMe } from "../features/auth/api";
import { useBusiness } from "../features/business/api";
import { useEmailSettings } from "../features/mail/api";
import { usePaymentSummary } from "../features/payments/api";
import { Logo } from "./Logo";
import { Welcome } from "./Welcome";

type NavItem = { to: string; label: string; icon: LucideIcon };

const NAV: { title?: string; items: NavItem[] }[] = [
  { items: [{ to: "/", label: "Dashboard", icon: LayoutDashboard }] },
  {
    title: "Sales",
    items: [
      { to: "/bills", label: "Sales bills", icon: FileText },
      { to: "/companies", label: "Companies", icon: Building2 },
      { to: "/payments", label: "Payments", icon: Wallet },
    ],
  },
  {
    title: "Purchases",
    items: [
      { to: "/purchases", label: "Purchase bills", icon: ShoppingCart },
      { to: "/suppliers", label: "Suppliers", icon: Truck },
    ],
  },
  {
    title: "Accounts",
    items: [
      { to: "/gst", label: "GST", icon: Landmark },
      { to: "/reports", label: "Reports", icon: ChartColumn },
    ],
  },
  {
    title: "Setup",
    items: [
      { to: "/gmail", label: "Gmail", icon: Mail },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

// Phones: the most used pages in a bar at the bottom; the rest are under "More".
const TABS: NavItem[] = [
  { to: "/", label: "Home", icon: LayoutDashboard },
  { to: "/bills", label: "Sales", icon: FileText },
  { to: "/purchases", label: "Purchases", icon: ShoppingCart },
  { to: "/payments", label: "Payments", icon: Wallet },
];

const COLLAPSED_KEY = "kanagavel.sidebar-collapsed";

/** true / false once the logo was clicked; null = automatic (icons on tablets, names on big screens). */
function readCollapsed(): boolean | null {
  try {
    const saved = localStorage.getItem(COLLAPSED_KEY);
    return saved === "1" ? true : saved === "0" ? false : null;
  } catch {
    return null;
  }
}

function useBusinessName() {
  return useBusiness().data?.name || "Kanagavel Enterprises";
}

/** Red count on Payments, "Set up" on Gmail. */
function useBadges() {
  const due = usePaymentSummary().data?.due_count ?? 0;
  const gmailMissing = useEmailSettings().data?.configured === false;
  return {
    "/payments": due > 0 ? { text: String(due), tone: "red", title: `${due} bill${due === 1 ? "" : "s"} due for payment` } : null,
    "/gmail": gmailMissing ? { text: "Set up", tone: "amber", title: "Connect Gmail to email bills" } : null,
  } as Record<string, { text: string; tone: "red" | "amber"; title: string } | null>;
}

const BADGE = {
  red: "bg-red-600 text-white",
  amber: "bg-amber-100 text-amber-800",
};

/**
 * The menu. ``labels``: "always" (phone drawer), "wide" (only on large screens; an icon rail
 * on tablets) or "never" (collapsed rail).
 */
function NavLinks({ labels, onNavigate }: { labels: "always" | "wide" | "never"; onNavigate?: () => void }) {
  const badges = useBadges();
  const text = labels === "always" ? "" : labels === "wide" ? "hidden lg:inline" : "hidden";
  const heading = labels === "always" ? "" : labels === "wide" ? "hidden lg:block" : "hidden";
  return (
    <nav className="flex-1 space-y-3 overflow-y-auto px-3 py-3" aria-label="Main">
      {NAV.map((group, g) => (
        <div key={g}>
          {group.title && (
            <p className={`mb-1 px-3 text-xs font-semibold tracking-wide text-slate-400 uppercase ${heading}`}>{group.title}</p>
          )}
          {g > 0 && labels !== "always" && <hr className={`mx-2 mb-2 border-slate-200 ${labels === "wide" ? "lg:hidden" : ""}`} />}
          <div className="space-y-0.5">
            {group.items.map(({ to, label, icon: Icon }) => {
              const badge = badges[to];
              return (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={onNavigate}
                  title={labels === "always" ? undefined : label}
                  className={({ isActive }) =>
                    `relative flex items-center gap-3 rounded-lg px-3 py-2 text-[15px] font-medium transition-colors ${
                      isActive ? "bg-brand-700 text-white" : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                    }`
                  }
                >
                  <Icon className="size-5 shrink-0" aria-hidden />
                  <span className={text}>{label}</span>
                  {badge && (
                    <>
                      <span
                        className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-bold ${BADGE[badge.tone]} ${text}`}
                        title={badge.title}
                      >
                        {badge.text}
                      </span>
                      {labels !== "always" && (
                        <span
                          className={`absolute top-1.5 left-7 size-2.5 rounded-full ring-2 ring-white ${badge.tone === "red" ? "bg-red-600" : "bg-amber-400"} ${labels === "wide" ? "lg:hidden" : ""}`}
                          aria-label={badge.title}
                        />
                      )}
                    </>
                  )}
                </NavLink>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

function NewButtons({ labels, onNavigate }: { labels: "always" | "wide" | "never"; onNavigate?: () => void }) {
  const full = labels === "always" ? "flex" : labels === "wide" ? "hidden lg:flex" : "hidden";
  const icon = labels === "always" ? "hidden" : labels === "wide" ? "flex lg:hidden" : "flex";
  return (
    <div className="px-3 pt-3">
      <div className={`${full} gap-2`}>
        <Link
          to="/bills/new"
          onClick={onNavigate}
          className="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-brand-700 px-3 py-2 text-sm font-semibold text-white hover:bg-brand-800"
        >
          <Plus className="size-4" aria-hidden /> Sales bill
        </Link>
        <Link
          to="/purchases/new"
          onClick={onNavigate}
          className="flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold text-brand-800 ring-1 ring-slate-300 hover:bg-slate-50"
        >
          <Plus className="size-4" aria-hidden /> Purchase
        </Link>
      </div>
      <Link
        to="/bills/new"
        title="New sales bill"
        aria-label="New sales bill"
        className={`${icon} mx-auto size-11 items-center justify-center rounded-lg bg-brand-700 text-white hover:bg-brand-800`}
      >
        <Plus className="size-5" aria-hidden />
      </Link>
    </div>
  );
}

/** Logo and business name. With ``onToggle`` (sidebar), the logo opens and closes the menu. */
function Brand({ labels, onToggle }: { labels: "always" | "wide" | "never"; onToggle?: () => void }) {
  const name = useBusinessName();
  const text = labels === "always" ? "" : labels === "wide" ? "hidden lg:block" : "hidden";
  const nameLink = (
    <Link to="/" className={`line-clamp-2 text-[16px] leading-tight font-semibold text-slate-900 ${text}`} title={name}>
      {name}
    </Link>
  );
  if (!onToggle) {
    return (
      <Link to="/" className="flex min-h-[68px] items-center gap-3 border-b border-slate-200 px-4 py-3" title={name}>
        <Logo className="size-10" />
        <span className={`line-clamp-2 text-[16px] leading-tight font-semibold text-slate-900 ${text}`}>{name}</span>
      </Link>
    );
  }
  return (
    <div className="flex min-h-[68px] items-center gap-3 border-b border-slate-200 px-4 py-3">
      <button
        type="button"
        onClick={onToggle}
        className="rounded-xl transition-transform hover:scale-105 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 active:scale-95"
        title="Open or close the menu"
        aria-label="Open or close the menu"
      >
        <Logo className="size-10" />
      </button>
      {nameLink}
    </div>
  );
}

function Account({ labels }: { labels: "always" | "wide" | "never" }) {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const text = labels === "always" ? "" : labels === "wide" ? "hidden lg:inline" : "hidden";
  const block = labels === "always" ? "" : labels === "wide" ? "hidden lg:block" : "hidden";
  const onLogout = () => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });
  return (
    <div className="border-t border-slate-200 p-3">
      <p className={`truncate px-3 pb-2 text-sm text-slate-500 ${block}`}>
        Logged in as <span className="font-medium text-slate-700">{me.data?.username}</span>
      </p>
      <button
        type="button"
        onClick={onLogout}
        title="Log out"
        className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-[15px] font-medium text-slate-700 hover:bg-slate-100"
      >
        <LogOut className="size-5 shrink-0" aria-hidden /> <span className={text}>Log out</span>
      </button>
    </div>
  );
}

function BottomTabs({ onMore }: { onMore: () => void }) {
  const badges = useBadges();
  const item = "flex flex-1 flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-medium";
  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
      aria-label="Quick"
    >
      {TABS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          className={({ isActive }) => `${item} relative ${isActive ? "text-brand-700" : "text-slate-500"}`}
        >
          <Icon className="size-6" aria-hidden />
          {label}
          {badges[to] && <span className="absolute top-1.5 left-1/2 ml-2 size-2.5 rounded-full bg-red-600 ring-2 ring-white" />}
        </NavLink>
      ))}
      <button type="button" onClick={onMore} className={`${item} text-slate-500`}>
        <Menu className="size-6" aria-hidden />
        More
      </button>
    </nav>
  );
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const name = useBusinessName();
  const labels = collapsed === true ? "never" : collapsed === false ? "always" : "wide";

  useEffect(() => {
    document.title = name;
  }, [name]);

  const toggle = () =>
    setCollapsed((c) => {
      const now = c ?? !window.matchMedia("(min-width: 1024px)").matches; // what is on screen
      try {
        localStorage.setItem(COLLAPSED_KEY, now ? "0" : "1");
      } catch {
        // not remembered; fine
      }
      return !now;
    });

  return (
    <div className="flex h-full">
      <Welcome name={name} />

      {/* Tablet and up: an icon rail, with labels on large screens unless collapsed */}
      <aside
        className={`hidden shrink-0 flex-col border-r border-slate-200 bg-white md:flex ${
          labels === "never" ? "w-[76px]" : labels === "always" ? "w-64" : "w-[76px] lg:w-64"
        }`}
      >
        <Brand labels={labels} onToggle={toggle} />
        <NewButtons labels={labels} />
        <NavLinks labels={labels} />
        <Account labels={labels} />
      </aside>

      {/* Phones: full menu slides in from "More" or the top-left button */}
      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="relative flex h-full w-72 max-w-[85%] flex-col bg-white shadow-xl">
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="absolute top-4 right-3 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              aria-label="Close menu"
            >
              <X className="size-5" />
            </button>
            <Brand labels="always" />
            <NewButtons labels="always" onNavigate={() => setOpen(false)} />
            <NavLinks labels="always" onNavigate={() => setOpen(false)} />
            <Account labels="always" />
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
          <Logo className="size-8" />
          <span className="min-w-0 flex-1 truncate font-semibold text-slate-900">{name}</span>
          <Link
            to="/bills/new"
            className="flex items-center gap-1 rounded-lg bg-brand-700 px-3 py-2 text-sm font-semibold text-white"
            aria-label="New sales bill"
          >
            <Plus className="size-4" aria-hidden /> Bill
          </Link>
        </header>
        <main className="flex-1 overflow-y-auto pb-20 md:pb-0">
          <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
            <Outlet />
          </div>
        </main>
      </div>

      <BottomTabs onMore={() => setOpen(true)} />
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
  action?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {description && <p className="mt-1 text-[15px] text-slate-600">{description}</p>}
      </div>
      {action}
    </div>
  );
}
