import { useEffect, type KeyboardEvent } from "react";

/**
 * Enter moves to the next box, as in Excel, instead of saving a half-typed bill.
 * The last stop is the Save button, where Enter does save.
 */
export function enterMovesToNext(e: KeyboardEvent<HTMLFormElement>) {
  if (e.key !== "Enter" || e.defaultPrevented) return; // a suggestion list uses Enter to pick
  const here = e.target as HTMLElement;
  if (here.tagName === "BUTTON" || here.tagName === "A") return;
  // A text area makes a new line with Enter; one marked data-enter-moves only with Shift+Enter.
  if (here.tagName === "TEXTAREA" && (here.dataset.enterMoves === undefined || e.shiftKey)) return;
  e.preventDefault();
  const stops = [
    ...e.currentTarget.querySelectorAll<HTMLElement>(
      'input:not([type="file"]):not([type="hidden"]):not(:disabled), select:not(:disabled), textarea:not(:disabled), button[type="submit"]:not(:disabled)',
    ),
  ];
  stops[stops.indexOf(here) + 1]?.focus();
}

/** While there are unsaved changes, ask before a link or closing the tab throws them away. */
export function useWarnBeforeLeaving(unsaved: boolean) {
  useEffect(() => {
    if (!unsaved) return;
    const onClose = (e: BeforeUnloadEvent) => e.preventDefault();
    const onClick = (e: MouseEvent) => {
      const link = (e.target as HTMLElement).closest?.("a[href]") as HTMLAnchorElement | null;
      if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
      if (!window.confirm("Leave this page? What you typed has not been saved.")) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", onClose);
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onClose);
      document.removeEventListener("click", onClick, true);
    };
  }, [unsaved]);
}
