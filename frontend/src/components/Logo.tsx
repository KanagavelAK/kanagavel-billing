/**
 * The "ke" logo (same drawing as public/logo.svg). With ``animate`` the tile pops in and the
 * letters draw themselves stroke by stroke (used by the welcome screen after logging in).
 */
export function Logo({ className = "size-9", animate = false }: { className?: string; animate?: boolean }) {
  const strokes = [
    "M17 13V50.6",
    "M31 28.6L17.5 40.2",
    "M22.9 35.6L32.2 50.6",
    "M35.8 39H55.3A9.1 9.1 0 1 0 53.1 45.2",
  ];
  return (
    <svg viewBox="0 0 64 64" className={`shrink-0 ${className}`} aria-hidden>
      <rect width="64" height="64" rx="14" fill="#145474" className={animate ? "logo-tile" : undefined} />
      <g transform="translate(-4.2 0)" fill="none" stroke="#fff" strokeWidth="5.4" strokeLinejoin="round">
        {strokes.map((d, i) => (
          <path
            key={d}
            d={d}
            pathLength={1}
            className={animate ? "logo-stroke" : undefined}
            style={animate ? { animationDelay: `${280 + i * 130}ms` } : undefined}
          />
        ))}
      </g>
    </svg>
  );
}
