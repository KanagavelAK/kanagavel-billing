/** Same checks as the backend (app/billing/gstin.py), for instant feedback while typing. */

const PATTERN = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

export function normalizeGstin(value: string): string {
  return value.replace(/\s+/g, "").toUpperCase();
}

function checkChar(first14: string): string {
  let total = 0;
  for (let i = 0; i < first14.length; i++) {
    const product = CHARS.indexOf(first14[i]) * (i % 2 ? 2 : 1);
    total += Math.floor(product / 36) + (product % 36);
  }
  return CHARS[(36 - (total % 36)) % 36];
}

/** Returns a message if the GSTIN is wrong, otherwise undefined. */
export function gstinProblem(value: string): string | undefined {
  const gstin = normalizeGstin(value);
  if (!PATTERN.test(gstin)) {
    return "GSTIN must be 15 characters: 2-digit state code, 10-character PAN, then 3 more";
  }
  if (checkChar(gstin.slice(0, 14)) !== gstin[14]) {
    return "This GSTIN looks mistyped (the last character doesn't match)";
  }
  return undefined;
}
