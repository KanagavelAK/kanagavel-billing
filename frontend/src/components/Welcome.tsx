import { useEffect, useState } from "react";

import { Logo } from "./Logo";

const FLAG = "kanagavel.welcome";
const SHOW_MS = 1250; // logo pops in, "ke" draws, the name rises
const FADE_MS = 280;

/** Called right after a successful login: the next app screen opens with the welcome. */
export function requestWelcome() {
  try {
    sessionStorage.setItem(FLAG, "1");
  } catch {
    // storage blocked: just no welcome
  }
}

function takeWelcome() {
  try {
    const wanted = sessionStorage.getItem(FLAG) === "1";
    sessionStorage.removeItem(FLAG);
    return wanted && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

/**
 * About 1.5 seconds of logo after logging in, over the dashboard while it loads.
 * Only after a login (not on refresh); a click or any key skips it.
 */
export function Welcome({ name }: { name: string }) {
  const [stage, setStage] = useState<"show" | "fade" | "done">(() => (takeWelcome() ? "show" : "done"));

  useEffect(() => {
    if (stage === "show") {
      const timer = setTimeout(() => setStage("fade"), SHOW_MS);
      const skip = () => setStage("fade");
      window.addEventListener("keydown", skip);
      return () => {
        clearTimeout(timer);
        window.removeEventListener("keydown", skip);
      };
    }
    if (stage === "fade") {
      const timer = setTimeout(() => setStage("done"), FADE_MS);
      return () => clearTimeout(timer);
    }
  }, [stage]);

  if (stage === "done") return null;
  return (
    <div
      onClick={() => setStage("fade")}
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center gap-5 bg-white ${stage === "fade" ? "welcome-out" : ""}`}
      role="status"
      aria-label={`Welcome to ${name}`}
    >
      <Logo animate className="size-24" />
      <p className="welcome-rise text-2xl font-semibold text-slate-900" style={{ animationDelay: "700ms" }}>
        {name}
      </p>
    </div>
  );
}
