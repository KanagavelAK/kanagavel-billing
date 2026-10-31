import type { ReactNode } from "react";

import { useSetupStatus } from "../features/auth/api";
import { Logo } from "./Logo";

/** Centered card used by the login, forgot/reset password and setup screens. */
export function AuthLayout({
  title,
  subtitle,
  children,
  wide = false,
}: {
  title: string;
  subtitle?: ReactNode;
  children: ReactNode;
  wide?: boolean;
}) {
  const name = useSetupStatus().data?.business_name || "Kanagavel Enterprises";
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-4 py-10">
      <div className={`w-full ${wide ? "max-w-2xl" : "max-w-md"}`}>
        <div className="mb-6 flex items-center justify-center gap-3">
          <Logo className="size-11" />
          <span className="text-xl font-semibold text-slate-900">{name}</span>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
          {subtitle && <p className="mt-1.5 text-[15px] text-slate-600">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}
