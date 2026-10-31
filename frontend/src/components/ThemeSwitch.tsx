import { Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";

const KEY = "kanagavel.theme";
const CHANGED = "kanagavel-theme";

export function isDark() {
  return document.documentElement.classList.contains("dark");
}

/** Switch light/dark, fading the colours over (public/theme.js applies the saved choice on load). */
function applyTheme(dark: boolean) {
  const root = document.documentElement;
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!calm) {
    root.classList.add("theme-fade");
    window.setTimeout(() => root.classList.remove("theme-fade"), 400);
  }
  root.classList.toggle("dark", dark);
  window.dispatchEvent(new Event(CHANGED)); // keeps every switch on the page in step
  try {
    localStorage.setItem(KEY, dark ? "dark" : "light");
  } catch {
    // not remembered; fine
  }
}

/** Sun / moon switch: the knob slides to the side of the theme in use. */
export function ThemeSwitch({ small = false }: { small?: boolean }) {
  const [dark, setDark] = useState(isDark);
  useEffect(() => {
    const sync = () => setDark(isDark());
    window.addEventListener(CHANGED, sync);
    return () => window.removeEventListener(CHANGED, sync);
  }, []);
  const toggle = () => applyTheme(!dark);
  const size = small ? { box: "h-8 w-[60px]", knob: "size-6", move: "translate-x-7", icon: "size-3.5" } : { box: "h-9 w-[68px]", knob: "size-7", move: "translate-x-8", icon: "size-4" };
  return (
    <button
      type="button"
      role="switch"
      aria-checked={dark}
      aria-label="Dark theme"
      title={dark ? "Switch to light theme" : "Switch to dark theme"}
      onClick={toggle}
      className={`relative inline-flex shrink-0 items-center rounded-full border border-slate-300 bg-slate-100 p-0.5 transition-colors duration-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 ${size.box}`}
    >
      <Sun className={`absolute left-2 ${size.icon} text-amber-500 transition-opacity duration-300 ${dark ? "opacity-40" : "opacity-0"}`} aria-hidden />
      <Moon className={`absolute right-2 ${size.icon} text-slate-500 transition-opacity duration-300 ${dark ? "opacity-0" : "opacity-60"}`} aria-hidden />
      <span
        className={`relative flex ${size.knob} items-center justify-center rounded-full bg-white shadow-md transition-transform duration-300 ease-out motion-reduce:transition-none ${dark ? size.move : "translate-x-0"}`}
      >
        {dark ? (
          <Moon className={`${size.icon} text-sky-300`} aria-hidden />
        ) : (
          <Sun className={`${size.icon} text-amber-500`} aria-hidden />
        )}
      </span>
    </button>
  );
}
