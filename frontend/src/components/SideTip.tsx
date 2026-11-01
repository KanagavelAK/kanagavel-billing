import { useState, type FocusEvent, type MouseEvent } from "react";
import { createPortal } from "react-dom";

type Tip = { label: string; top: number; left: number };
export type TipFor = (label: string, always?: boolean) => {
  onMouseEnter: (e: MouseEvent<HTMLElement>) => void;
  onMouseLeave: () => void;
  onFocus: (e: FocusEvent<HTMLElement>) => void;
  onBlur: () => void;
};

/**
 * Names beside the sidebar icons, shown the moment the mouse is over one (the browser's own
 * tooltip waits about a second). Drawn on <body>, so the sidebar's edges don't cut it off.
 * ``iconsOnly`` says whether the names are hidden right now; ``always`` shows the tip anyway.
 */
export function useSideTips(iconsOnly: () => boolean) {
  const [tip, setTip] = useState<Tip | null>(null);
  const hide = () => setTip(null);

  const show = (target: HTMLElement, label: string, always: boolean) => {
    if (!always && !iconsOnly()) return;
    const box = target.getBoundingClientRect();
    const edge = target.closest("[data-sidebar]")?.getBoundingClientRect().right ?? box.right;
    setTip({ label, top: box.top + box.height / 2, left: edge + 10 });
  };

  const tipFor: TipFor = (label, always = false) => ({
    onMouseEnter: (e) => show(e.currentTarget, label, always),
    onMouseLeave: hide,
    onFocus: (e) => show(e.currentTarget, label, always),
    onBlur: hide,
  });

  const element =
    tip &&
    createPortal(
      // The link or button already carries the name for screen readers.
      <div
        key={tip.label}
        aria-hidden
        className="side-tip pointer-events-none fixed z-50 -translate-y-1/2 rounded-md bg-slate-900 px-2.5 py-1.5 text-sm font-medium whitespace-nowrap text-slate-50 shadow-lg"
        style={{ top: tip.top, left: tip.left }}
      >
        <span className="absolute top-1/2 -left-1 size-2 -translate-y-1/2 rotate-45 bg-slate-900" />
        {tip.label}
      </div>,
      document.body,
    );

  return { tipFor, hide, element };
}
