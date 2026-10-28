/**
 * Live bill arithmetic for the editor, in whole paise so there are no rounding surprises.
 * Mirrors the backend (app/bills/service.py, app/billing/gst.py): round half up to paise.
 * The saved bill always uses the backend's numbers.
 */

const MONEY = /^\d{1,12}(\.\d{0,2})?$/;
const QTY = /^\d{1,9}(\.\d{0,3})?$/;
const RATE = /^\d{1,3}(\.\d{0,2})?$/;

function clean(text: string) {
  return text.replace(/[,\s]/g, "");
}

/** Divide two non-negative integers, rounding half up. */
function divRound(numerator: number, denominator: number) {
  return Math.floor((2 * numerator + denominator) / (2 * denominator));
}

function scaled(text: string, pattern: RegExp, decimals: number): number | null {
  const t = clean(text);
  if (!t || !pattern.test(t)) return null;
  const [whole, frac = ""] = t.split(".");
  return Number(whole) * 10 ** decimals + Number(frac.padEnd(decimals, "0") || 0);
}

export const parsePaise = (text: string) => scaled(text, MONEY, 2);
export const parseQtyMilli = (text: string) => scaled(text, QTY, 3);
export const parseRateHundredths = (text: string) => {
  const value = scaled(text, RATE, 2);
  return value !== null && value <= 10000 ? value : null;
};

/** Quantity x rate when both are filled in, otherwise the typed amount. */
export function lineAmount(qty: string, rate: string, amount: string) {
  const q = parseQtyMilli(qty);
  const r = parsePaise(rate);
  if (q !== null && r !== null && q > 0) return { paise: divRound(q * r, 1000), computed: true };
  return { paise: parsePaise(amount), computed: false };
}

function rateText(hundredths: number) {
  return String(Number((hundredths / 100).toFixed(3)));
}

export type TaxLine = { label: string; paise: number };

export function gstLines(subtotal: number, rateHundredths: number, intraState: boolean): TaxLine[] {
  if (intraState) {
    const half = divRound(subtotal * rateHundredths, 20000);
    const label = rateText(rateHundredths / 2);
    return [
      { label: `Add:  CGST ${label}%`, paise: half },
      { label: `Add:  SGST ${label}%`, paise: half },
    ];
  }
  return [
    { label: `Add:  IGST ${rateText(rateHundredths)}%`, paise: divRound(subtotal * rateHundredths, 10000) },
  ];
}

/** "29,500.00" — Indian digit grouping. */
export function rupees(paise: number) {
  return new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(
    paise / 100,
  );
}

/** Amount strings from the API ("29500.00") to paise. */
export function apiPaise(text: string) {
  return parsePaise(text) ?? 0;
}

const ONES = [
  "", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
  "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
];
const TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];

function belowHundred(n: number) {
  return n < 20 ? ONES[n] : `${TENS[Math.floor(n / 10)]} ${ONES[n % 10]}`.trim();
}

function belowThousand(n: number) {
  const parts = [];
  if (n >= 100) parts.push(`${ONES[Math.floor(n / 100)]} hundred`);
  if (n % 100) parts.push(belowHundred(n % 100));
  return parts.join(" ");
}

function integerWords(n: number): string {
  if (n === 0) return "zero";
  const parts = [];
  const crores = Math.floor(n / 10_000_000);
  if (crores) parts.push(`${integerWords(crores)} crore`);
  const lakhs = Math.floor((n % 10_000_000) / 100_000);
  if (lakhs) parts.push(`${belowHundred(lakhs)} lakh`);
  const thousands = Math.floor((n % 100_000) / 1000);
  if (thousands) parts.push(`${belowHundred(thousands)} thousand`);
  if (n % 1000) parts.push(belowThousand(n % 1000));
  return parts.join(" ");
}

/** Same wording as the bill: "Twenty nine thousand five hundred Only". */
export function amountInWords(paise: number) {
  let words = integerWords(Math.floor(paise / 100));
  if (paise % 100) words += ` and ${belowHundred(paise % 100)} paise`;
  return `${words[0].toUpperCase()}${words.slice(1)} Only`;
}

/** Financial year start (April) for a "YYYY-MM-DD" date. */
export function fyOf(isoDate: string) {
  const year = Number(isoDate.slice(0, 4));
  return Number(isoDate.slice(5, 7)) >= 4 ? year : year - 1;
}

export function fyLabel(fy: number) {
  return `${fy} (Apr ${fy} – Mar ${fy + 1})`;
}

/** "2026-03-02" → "02/03/2026", as printed on the bill. */
export function displayDate(isoDate: string) {
  const [y, m, d] = isoDate.split("-");
  return `${d}/${m}/${y}`;
}

export function todayIso() {
  return new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD in local time
}
