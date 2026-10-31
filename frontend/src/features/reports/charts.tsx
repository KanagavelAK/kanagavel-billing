/** Bar charts for the GST page and the reports (Recharts). Amounts are in paise. */

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { rupees } from "../bills/calc";

// Validated pair (blue / orange): passes colour-blind and contrast checks on white.
export const SERIES = ["#2a78d6", "#eb6834"] as const;
const AXIS = { fontSize: 12, fill: "#64748b" };

/** ₹1.2Cr / ₹3.4L / ₹12K for axis ticks. */
function compact(paise: number) {
  const r = paise / 100;
  if (r >= 1e7) return `₹${(r / 1e7).toFixed(1).replace(/\.0$/, "")}Cr`;
  if (r >= 1e5) return `₹${(r / 1e5).toFixed(1).replace(/\.0$/, "")}L`;
  if (r >= 1e3) return `₹${Math.round(r / 1e3)}K`;
  return `₹${Math.round(r)}`;
}

type TipRow = { name: string; value: number; color?: string };

function TipBox({ title, rows, extra }: { title: string; rows: TipRow[]; extra?: string }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-md">
      <p className="mb-1 font-semibold text-slate-900">{title}</p>
      {rows.map((r) => (
        <p key={r.name} className="flex items-center gap-2 text-slate-700">
          {r.color && <span className="size-2.5 rounded-sm" style={{ background: r.color }} aria-hidden />}
          {r.name}: <strong className="tabular-nums text-slate-900">₹{rupees(r.value)}</strong>
        </p>
      ))}
      {extra && <p className="mt-1 text-slate-600">{extra}</p>}
    </div>
  );
}

const chartBox = "h-64 w-full sm:h-72";

/** One bar per month (sales or purchases), e.g. a company's monthly billing. */
export function MonthlyBars({ data, name }: { data: { label: string; value: number }[]; name: string }) {
  return (
    <div className={chartBox} role="img" aria-label={`${name} by month (bar chart)`}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="rgba(148,163,184,0.3)" />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: "rgba(148,163,184,0.6)" }} interval="preserveStartEnd" />
          <YAxis tick={AXIS} tickLine={false} axisLine={false} tickFormatter={compact} width={56} />
          <Tooltip
            cursor={{ fill: "rgba(148,163,184,0.15)" }}
            content={({ active, payload, label }) =>
              active && payload?.length ? (
                <TipBox title={String(label)} rows={[{ name, value: Number(payload[0].value) }]} />
              ) : null
            }
          />
          <Bar dataKey="value" name={name} fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={24} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export type GstPoint = { label: string; collected: number; credit: number; payable: number };

/** GST collected on sales next to GST paid on purchases, for each month. */
export function GstBars({ data }: { data: GstPoint[] }) {
  return (
    <div>
      <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-700" aria-label="Legend">
        <li className="flex items-center gap-2">
          <span className="size-3 rounded-sm" style={{ background: SERIES[0] }} aria-hidden /> GST collected on sales
        </li>
        <li className="flex items-center gap-2">
          <span className="size-3 rounded-sm" style={{ background: SERIES[1] }} aria-hidden /> GST paid on purchases (credit)
        </li>
      </ul>
      <div className={chartBox} role="img" aria-label="GST collected and GST paid by month (bar chart); the table below has the numbers">
        <ResponsiveContainer>
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2}>
            <CartesianGrid vertical={false} stroke="rgba(148,163,184,0.3)" />
            <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: "rgba(148,163,184,0.6)" }} interval="preserveStartEnd" />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} tickFormatter={compact} width={56} />
            <Tooltip
              cursor={{ fill: "rgba(148,163,184,0.15)" }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const point = payload[0].payload as GstPoint;
                return (
                  <TipBox
                    title={String(label)}
                    rows={[
                      { name: "Collected", value: point.collected, color: SERIES[0] },
                      { name: "Credit", value: point.credit, color: SERIES[1] },
                    ]}
                    extra={`To pay: ₹${rupees(point.payable)}`}
                  />
                );
              }}
            />
            <Bar dataKey="collected" name="GST collected" fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={24} />
            <Bar dataKey="credit" name="GST credit" fill={SERIES[1]} radius={[4, 4, 0, 0]} maxBarSize={24} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
