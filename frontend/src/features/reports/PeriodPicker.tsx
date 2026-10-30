import { useSearchParams } from "react-router";

import { displayDate, fyLabel, fyOf, todayIso } from "../bills/calc";
import { useFirstYear, type Period } from "./api";

type Mode = "fy" | "month" | "custom";

const MONTHS = "January February March April May June July August September October November December".split(" ");

function lastDay(month: string) {
  const [y, m] = month.split("-").map(Number);
  return `${month}-${String(new Date(y, m, 0).getDate()).padStart(2, "0")}`;
}

/**
 * The report period, kept in the address (?mode=fy&fy=2026, ?mode=month&month=2026-05,
 * ?mode=custom&start=…&end=…) so it survives switching tabs and opening a company.
 */
export function usePeriod(): { period: Period; label: string; mode: Mode } {
  // label: short, for sentences and tiles ("2026-27", "May 2026", "01/05/2026 – 31/05/2026").
  const [params] = useSearchParams();
  const today = todayIso();
  const mode = (params.get("mode") as Mode) || "fy";
  if (mode === "month") {
    const month = params.get("month") || today.slice(0, 7);
    const [y, m] = month.split("-").map(Number);
    return { mode, period: { start: `${month}-01`, end: lastDay(month) }, label: `${MONTHS[m - 1]} ${y}` };
  }
  if (mode === "custom") {
    const start = params.get("start") || `${today.slice(0, 7)}-01`;
    const end = params.get("end") || today;
    const [a, b] = start <= end ? [start, end] : [end, start];
    return { mode, period: { start: a, end: b }, label: `${displayDate(a)} – ${displayDate(b)}` };
  }
  const fy = Number(params.get("fy")) || fyOf(today);
  return { mode: "fy", period: { start: `${fy}-04-01`, end: `${fy + 1}-03-31` }, label: `${fy}-${String(fy + 1).slice(2)}` };
}

const control =
  "rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-[15px] shadow-sm focus:border-brand-500 focus:outline-2 focus:outline-brand-500/40";

export function PeriodPicker() {
  const [params, setParams] = useSearchParams();
  const { mode, period } = usePeriod();
  const first = useFirstYear().data ?? fyOf(todayIso());
  const current = fyOf(todayIso());
  const years = Array.from({ length: Math.max(current - first + 1, 1) }, (_, i) => current - i);

  const update = (changes: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) next.set(k, v);
    setParams(next, { replace: true });
  };

  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="text-sm font-medium text-slate-700">
        <span className="mb-1.5 block">Period</span>
        <select value={mode} onChange={(e) => update({ mode: e.target.value })} className={control}>
          <option value="fy">Whole year</option>
          <option value="month">One month</option>
          <option value="custom">From – to dates</option>
        </select>
      </label>
      {mode === "fy" && (
        <label className="text-sm font-medium text-slate-700">
          <span className="mb-1.5 block">Year</span>
          <select value={period.start.slice(0, 4)} onChange={(e) => update({ fy: e.target.value })} className={control}>
            {years.map((y) => (
              <option key={y} value={y}>
                {fyLabel(y)}
              </option>
            ))}
          </select>
        </label>
      )}
      {mode === "month" && (
        <label className="text-sm font-medium text-slate-700">
          <span className="mb-1.5 block">Month</span>
          <input
            type="month"
            value={period.start.slice(0, 7)}
            max={todayIso().slice(0, 7)}
            onChange={(e) => e.target.value && update({ month: e.target.value })}
            className={control}
          />
        </label>
      )}
      {mode === "custom" && (
        <>
          <label className="text-sm font-medium text-slate-700">
            <span className="mb-1.5 block">From</span>
            <input type="date" value={period.start} onChange={(e) => e.target.value && update({ start: e.target.value })} className={control} />
          </label>
          <label className="text-sm font-medium text-slate-700">
            <span className="mb-1.5 block">To</span>
            <input type="date" value={period.end} onChange={(e) => e.target.value && update({ end: e.target.value })} className={control} />
          </label>
        </>
      )}
    </div>
  );
}
