import { useId, useState, type KeyboardEvent } from "react";

import type { Material } from "../materials/api";

const MAX_SUGGESTIONS = 8;

/** Names starting with the typed text first, then names containing it (like the backend search). */
export function suggest(materials: Material[], text: string): Material[] {
  const term = text.trim().toLowerCase().replace(/\s+/g, " ");
  if (!term) return [];
  const starts: Material[] = [];
  const contains: Material[] = [];
  for (const m of materials) {
    const name = m.name.toLowerCase();
    if (name === term) continue;
    if (name.startsWith(term)) starts.push(m);
    else if (name.includes(term)) contains.push(m);
  }
  return [...starts, ...contains].slice(0, MAX_SUGGESTIONS);
}

/**
 * Text box that shows matching material names while typing.
 * ↑/↓ choose, Enter or Tab take the highlighted name, Esc closes the list.
 * With ``multiline``, Shift+Enter starts a new line in the box (Enter still moves on).
 */
export function MaterialInput({
  value,
  onChange,
  onPick,
  materials,
  multiline = false,
  className = "",
  ...props
}: {
  value: string;
  onChange: (value: string) => void;
  onPick: (material: Material) => void;
  materials: Material[];
  multiline?: boolean;
  className?: string;
  placeholder?: string;
  title?: string;
  "aria-label"?: string;
}) {
  const listId = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const options = open ? suggest(materials, value) : [];
  const shown = options.length > 0;

  const pick = (material: Material) => {
    onPick(material);
    setOpen(false);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    if (!shown) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (a + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a - 1 + options.length) % options.length);
    } else if (e.key === "Enter" && e.shiftKey) {
      setOpen(false); // a new line, not a name from the list
    } else if (e.key === "Enter") {
      e.preventDefault();
      pick(options[active]);
    } else if (e.key === "Tab") {
      pick(options[active]); // and let Tab move on to the next cell
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };
  const box = {
    ...props,
    value,
    role: "combobox",
    "aria-autocomplete": "list",
    "aria-expanded": shown,
    "aria-controls": listId,
    "aria-activedescendant": shown ? `${listId}-${active}` : undefined,
    autoComplete: "off",
    onChange: (e: { target: { value: string } }) => {
      onChange(e.target.value);
      setOpen(true);
      setActive(0);
    },
    onBlur: () => setOpen(false),
    onKeyDown,
  } as const;

  return (
    <div className="relative">
      {multiline ? (
        // Grows with its lines; Enter moves on (see enterMovesToNext), Shift+Enter adds a line.
        <textarea {...box} rows={1} data-enter-moves="" className={`${className} resize-none [field-sizing:content]`} />
      ) : (
        <input {...box} className={className} />
      )}
      {shown && (
        <ul
          id={listId}
          role="listbox"
          className="absolute top-full left-0 z-20 mt-1 max-h-72 w-full min-w-64 overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 text-[15px] shadow-lg"
        >
          {options.map((m, i) => (
            <li
              key={m.id}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault(); // keep focus in the box
                pick(m);
              }}
              onMouseEnter={() => setActive(i)}
              className={`flex cursor-pointer items-baseline justify-between gap-3 px-3 py-1.5 ${
                i === active ? "bg-brand-700 text-white" : "text-slate-800"
              }`}
            >
              <span>{m.name}</span>
              {(m.hsn_sac || m.unit) && (
                <span className={`text-xs ${i === active ? "text-brand-100" : "text-slate-500"}`}>
                  {[m.hsn_sac, m.unit].filter(Boolean).join(" · ")}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
