import { ArrowDownWideNarrow, ArrowUpNarrowWide } from "lucide-react";
import { useId, useState } from "react";

export type Order = "newest" | "oldest";

/** The list's order, remembered on this computer. Lists come from the server newest first. */
export function useOrder(list: string) {
  const key = `kanagavel.order.${list}`;
  const [order, setOrder] = useState<Order>(() => {
    try {
      return localStorage.getItem(key) === "oldest" ? "oldest" : "newest";
    } catch {
      return "newest";
    }
  });
  const change = (next: Order) => {
    setOrder(next);
    try {
      localStorage.setItem(key, next);
    } catch {
      // Not saved; the choice still works until the page is closed.
    }
  };
  const arrange = <T,>(newestFirst: T[]) => (order === "newest" ? newestFirst : [...newestFirst].reverse());
  return { order, setOrder: change, arrange };
}

const OPTIONS = [
  { value: "newest", label: "Newest first", Icon: ArrowDownWideNarrow },
  { value: "oldest", label: "Oldest first", Icon: ArrowUpNarrowWide },
] as const;

export function OrderSwitch({ order, onChange }: { order: Order; onChange: (order: Order) => void }) {
  const labelId = useId();
  return (
    <div className="text-sm font-medium text-slate-700">
      <span id={labelId} className="mb-1.5 block">
        Order
      </span>
      <div
        role="radiogroup"
        aria-labelledby={labelId}
        className="inline-flex rounded-lg border border-slate-300 bg-white p-1 shadow-sm"
      >
        {OPTIONS.map(({ value, label, Icon }) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={order === value}
            onClick={() => onChange(value)}
            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[15px] transition-colors ${
              order === value ? "bg-brand-700 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <Icon className="size-4" aria-hidden /> {label}
          </button>
        ))}
      </div>
    </div>
  );
}
