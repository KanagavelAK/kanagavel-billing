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
import { useSideTips, type TipFor } from "./SideTip";
import { ThemeSwitch } from "./ThemeSwitch";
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
  return useBusiness().data?.name || "Kanagavel Enterpreses";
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

type Mode = "always" | "wide" | "never";

/**
 * The sidebar never swaps parts in or out while it opens and closes: everything stays in
 * place, the width glides, and the words fade (and are clipped by the narrowing sidebar).
 * "always" = names shown; "never" = icons only; "wide" = icons on tablets, names on big screens.
 */
const FADE = "transition-opacity duration-[400ms] ease-in-out motion-reduce:transition-none";
function shown(mode: Mode) {
  if (mode === "always") return `${FADE} opacity-100`;
  if (mode === "never") return `${FADE} pointer-events-none opacity-0`;
  return `${FADE} pointer-events-none opacity-0 lg:pointer-events-auto lg:opacity-100`;
}
function onlyIcons(mode: Mode) {
  if (mode === "always") return `${FADE} opacity-0`;
  if (mode === "never") return `${FADE} opacity-100`;
  return `${FADE} opacity-100 lg:opacity-0`;
}

/** Icons lift a little under the mouse and press in when clicked, like a dock. */
const LIFT =
  "transition-transform duration-200 ease-out group-hover:-translate-y-0.5 group-hover:scale-110 group-active:scale-95 motion-reduce:transition-none";

type Tips = { tip?: TipFor; hideTip?: () => void };

function NavLinks({ mode, onNavigate, tip, hideTip }: { mode: Mode; onNavigate?: () => void } & Tips) {
  const badges = useBadges();
  return (
    <nav
      className="thin-scroll flex-1 space-y-2.5 overflow-x-hidden overflow-y-auto px-3 py-2.5"
      aria-label="Main"
      onScroll={hideTip}
    >
      {NAV.map((group, g) => (
        <div key={g}>
          {group.title && (
            <p
              className={`mb-1 px-3 text-xs font-semibold tracking-wide whitespace-nowrap text-slate-400 uppercase ${shown(mode)}`}
            >
              {group.title}
            </p>
          )}
          <div className="space-y-0.5">
            {group.items.map(({ to, label, icon: Icon }) => {
              const badge = badges[to];
              return (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  onClick={onNavigate}
                  {...tip?.(badge ? `${label} · ${badge.title}` : label)}
                  className={({ isActive }) =>
                    `group relative flex items-center gap-3 rounded-xl px-3 py-1.5 text-[15px] font-medium whitespace-nowrap transition-colors ${
                      isActive ? "bg-brand-700 text-white" : "text-slate-700 hover:bg-slate-100 hover:text-slate-900"
                    }`
                  }
                >
                  <Icon className={`size-5 shrink-0 ${LIFT}`} aria-hidden />
                  <span className={shown(mode)}>{label}</span>
                  {badge && (
                    <>
                      <span
                        className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-bold ${BADGE[badge.tone]} ${shown(mode)}`}
                        title={badge.title}
                      >
                        {badge.text}
                      </span>
                      <span
                        className={`absolute top-1.5 left-7 size-2.5 rounded-full ring-2 ring-white ${badge.tone === "red" ? "bg-red-600" : "bg-amber-400"} ${onlyIcons(mode)}`}
                        aria-label={badge.title}
                      />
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

/** "+ Sales bill" and "+ Purchase". With icons only, the first shrinks to a "+" and the second slides away. */
function NewButtons({ mode, onNavigate, tip }: { mode: Mode; onNavigate?: () => void } & Tips) {
  const grow = "transition-all duration-[400ms] ease-in-out motion-reduce:transition-none";
  const label =
    mode === "always"
      ? "max-w-32 opacity-100"
      : mode === "never"
        ? "max-w-0 opacity-0"
        : "max-w-0 opacity-0 lg:max-w-32 lg:opacity-100";
  const second =
    mode === "always"
      ? "grow px-3 opacity-100 ring-1"
      : mode === "never"
        ? "pointer-events-none grow-0 px-0 opacity-0 ring-0"
        : "pointer-events-none grow-0 px-0 opacity-0 ring-0 lg:pointer-events-auto lg:grow lg:px-3 lg:opacity-100 lg:ring-1";
  const gap = mode === "always" ? "gap-2" : mode === "never" ? "gap-0" : "gap-0 lg:gap-2";
  return (
    <div className={`flex px-3 pt-3 ${gap} ${grow}`}>
      <Link
        to="/bills/new"
        onClick={onNavigate}
        aria-label="New sales bill"
        {...tip?.("New sales bill")}
        className={`group flex min-w-11 grow basis-0 items-center justify-center overflow-hidden rounded-xl bg-brand-700 py-2.5 text-sm font-semibold whitespace-nowrap text-white hover:bg-brand-800 ${grow}`}
      >
        <Plus className={`size-4 shrink-0 ${LIFT}`} aria-hidden />
        <span className={`overflow-hidden ${grow} ${label}`}>&nbsp;Sales bill</span>
      </Link>
      <Link
        to="/purchases/new"
        onClick={onNavigate}
        aria-label="New purchase bill"
        className={`group flex min-w-0 basis-0 items-center justify-center overflow-hidden rounded-xl py-2.5 text-sm font-semibold whitespace-nowrap text-brand-800 ring-slate-300 hover:bg-slate-50 ${grow} ${second}`}
      >
        <Plus className={`size-4 shrink-0 ${LIFT}`} aria-hidden />
        &nbsp;Purchase
      </Link>
    </div>
  );
}

/** Logo and business name. With ``onToggle`` (sidebar), the logo opens and closes the menu. */
function Brand({ mode, onToggle, tip }: { mode: Mode; onToggle?: () => void } & Tips) {
  const name = useBusinessName();
  const logo = <Logo className="size-10" />;
  return (
    <div className="flex min-h-[68px] items-center gap-3 border-b border-slate-200 px-4 py-3">
      {onToggle ? (
        <button
          type="button"
          onClick={onToggle}
          className="shrink-0 rounded-xl transition-transform duration-200 ease-out hover:-translate-y-0.5 hover:scale-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 active:scale-95 motion-reduce:transition-none"
          aria-label="Open or close the menu"
          {...tip?.("Open or close the menu", true)}
        >
          {logo}
        </button>
      ) : (
        <Link to="/" className="shrink-0" aria-label="Dashboard">
          {logo}
        </Link>
      )}
      <Link
        to="/"
        title={name}
        className={`line-clamp-2 min-w-[150px] text-[16px] leading-tight font-semibold text-slate-900 ${shown(mode)}`}
      >
        {name}
      </Link>
    </div>
  );
}

function Account({ mode, tip }: { mode: Mode } & Tips) {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const onLogout = () => logout.mutate(undefined, { onSettled: () => navigate("/login", { replace: true }) });
  return (
    <div className="border-t border-slate-200 p-3">
      <p className={`truncate px-3 pb-2 text-sm whitespace-nowrap text-slate-500 ${shown(mode)}`}>
        Logged in as <span className="font-medium text-slate-700">{me.data?.username}</span>
      </p>
      <button
        type="button"
        onClick={onLogout}
        {...tip?.("Log out")}
        className="group flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] font-medium whitespace-nowrap text-slate-700 hover:bg-slate-100"
      >
        <LogOut className={`size-5 shrink-0 ${LIFT}`} aria-hidden /> <span className={shown(mode)}>Log out</span>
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

function today() {
  return new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const name = useBusinessName();
  const mode: Mode = collapsed === true ? "never" : collapsed === false ? "always" : "wide";
  const tips = useSideTips(
    () => mode === "never" || (mode === "wide" && !window.matchMedia("(min-width: 1024px)").matches),
  );

  useEffect(() => {
    document.title = name;
  }, [name]);

  const toggle = () => {
    tips.hide();
    setCollapsed((c) => {
      const now = c ?? !window.matchMedia("(min-width: 1024px)").matches; // what is on screen
      try {
        localStorage.setItem(COLLAPSED_KEY, now ? "0" : "1");
      } catch {
        // not remembered; fine
      }
      return !now;
    });
  };

  const close = () => setOpen(false);

  return (
    <div className="flex h-full">
      <Welcome name={name} />

      {/* Tablet and up: a floating panel, like a dock. The width glides, so the page beside it moves smoothly too. */}
      <aside
        className={`hidden shrink-0 py-3 pl-3 transition-[width] duration-[400ms] ease-in-out motion-reduce:transition-none md:flex ${
          mode === "never" ? "w-[88px]" : mode === "always" ? "w-[268px]" : "w-[88px] lg:w-[268px]"
        }`}
      >
        <div
          data-sidebar
          className="dock-float flex w-full min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white/90 shadow-lg backdrop-blur-lg transition-shadow duration-300 hover:shadow-xl"
        >
          <Brand mode={mode} onToggle={toggle} tip={tips.tipFor} />
          <NewButtons mode={mode} tip={tips.tipFor} />
          <NavLinks mode={mode} tip={tips.tipFor} hideTip={tips.hide} />
          <Account mode={mode} tip={tips.tipFor} />
        </div>
        {tips.element}
      </aside>

      {/* Phones: the full menu slides in from the left */}
      <div className={`fixed inset-0 z-40 md:hidden ${open ? "" : "pointer-events-none"}`} inert={!open}>
        <div
          className={`absolute inset-0 bg-slate-900/40 transition-opacity duration-[400ms] ${open ? "opacity-100" : "opacity-0"}`}
          onClick={close}
        />
        <aside
          className={`relative flex h-full w-72 max-w-[85%] flex-col bg-white shadow-xl transition-transform duration-[400ms] ease-out motion-reduce:transition-none ${
            open ? "translate-x-0" : "-translate-x-full"
          }`}
        >
          <button
            type="button"
            onClick={close}
            className="absolute top-4 right-3 z-10 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
            aria-label="Close menu"
          >
            <X className="size-5" />
          </button>
          <Brand mode="always" />
          <NewButtons mode="always" onNavigate={close} />
          <NavLinks mode="always" onNavigate={close} />
          <Account mode="always" />
        </aside>
      </div>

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
          <ThemeSwitch small />
          <Link
            to="/bills/new"
            className="flex items-center gap-1 rounded-lg bg-brand-700 px-3 py-2 text-sm font-semibold text-white"
            aria-label="New sales bill"
          >
            <Plus className="size-4" aria-hidden /> Bill
          </Link>
        </header>
        <header className="hidden h-14 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 md:flex lg:px-8">
          <p className="truncate text-sm text-slate-500">{today()}</p>
          <ThemeSwitch />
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
