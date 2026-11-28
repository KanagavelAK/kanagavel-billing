/**
 * How many item rows a description takes on the printed bill: its own lines (Shift+Enter) and
 * long lines carried on in the next row. The same rules as backend/app/excel/fit.py and
 * renderer.item_rows_needed (backend/tests/test_item_lines.py checks the numbers match).
 */

// Calibri Bold widths in thousandths of the text size, for the characters space to "~".
const BOLD = [
  226, 326, 438, 498, 507, 729, 705, 233, 312, 312, 498, 498, 258, 306, 267, 430,
  507, 507, 507, 507, 507, 507, 507, 507, 507, 507, 276, 276, 498, 498, 498, 463,
  898, 606, 561, 529, 630, 488, 459, 637, 631, 267, 331, 547, 423, 874, 659, 676,
  532, 686, 563, 473, 495, 653, 591, 906, 551, 520, 478, 325, 430, 325, 498, 498,
  300, 494, 537, 418, 537, 503, 316, 474, 537, 246, 255, 480, 246, 813, 537, 538,
  537, 537, 355, 399, 347, 537, 473, 745, 459, 474, 397, 344, 475, 344, 498,
];
const OTHER = 507;

/** The description box (columns B to K) less a little room, in pixels at 100% zoom. */
export const DESCRIPTION_ROOM_PX = 669;
/** Descriptions print in Calibri Bold of this size. */
export const DESCRIPTION_SIZE = 16;
/** Item rows on the bill; an item's extra lines use them too. */
export const ITEM_ROWS = 12;
/** Bills this many months old or newer may have items of several lines. */
export const LINES_MONTHS = 6;

function textPx(text: string, size: number) {
  let units = 0;
  for (const char of text) {
    const code = char.codePointAt(0) ?? 0;
    units += code >= 32 && code < 127 ? BOLD[code - 32] : OTHER;
  }
  return (units / 1000) * size * (96 / 72);
}

/** Bits a line may be broken between: after a space, or after a comma. */
function pieces(line: string) {
  return (line.match(/[^\s,]*[\s,]*/g) ?? []).filter(Boolean);
}

function wrap(line: string, size = DESCRIPTION_SIZE, room = DESCRIPTION_ROOM_PX): string[] {
  const rows: string[] = [];
  let current = "";
  for (const piece of pieces(line.trim())) {
    if (textPx((current + piece).trimEnd(), size) <= room) {
      current += piece;
      continue;
    }
    if (current) {
      rows.push(current.trimEnd());
      current = "";
    }
    if (textPx(piece.trimEnd(), size) <= room) {
      current = piece;
    } else {
      // a single word longer than the box is cut where it must be
      let part = "";
      for (const char of piece.trimEnd()) {
        if (part && textPx(part + char, size) > room) {
          rows.push(part);
          part = "";
        }
        part += char;
      }
      current = part;
    }
  }
  if (current.trim()) rows.push(current.trimEnd());
  return rows;
}

/** Item rows one description takes on the bill. */
export function descriptionRows(text: string): number {
  const rows = text
    .split(/\r?\n/)
    .filter((line) => line.trim())
    .flatMap((line) => wrap(line));
  return Math.max(rows.length, 1);
}

/** The first bill date ("YYYY-MM-DD") that may have items of several lines: 6 months back. */
export function linesAllowedFrom(todayIso: string): string {
  const [y, m, d] = todayIso.split("-").map(Number);
  const months = y * 12 + (m - 1) - LINES_MONTHS;
  const year = Math.floor(months / 12);
  const month = (months % 12) + 1;
  const lastDay = new Date(year, month, 0).getDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${year}-${pad(month)}-${pad(Math.min(d, lastDay))}`;
}
