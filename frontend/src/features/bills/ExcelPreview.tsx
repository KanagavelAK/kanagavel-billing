/**
 * Draws a saved .xlsx bill the way Excel shows it (from /bills/:id/excel-preview):
 * the same column widths, row heights, merged cells, fonts, borders and number formats,
 * plus the logo shape. "Excel" mode adds column letters, row numbers and gridlines;
 * "Page" mode shows only the printed area on a white page.
 */
import { useQuery } from "@tanstack/react-query";
import { Download, Minus, Plus, X } from "lucide-react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { Alert, buttonClasses, FullPageSpinner } from "../../components/ui";
import { api, errorMessage } from "../../lib/api";
import { excelUrl } from "./api";

type Side = [style: string, color: string];

type SheetCell = {
  r: number;
  c: number;
  text: string;
  kind: "s" | "n" | "b" | "d";
  rowspan?: number;
  colspan?: number;
  borders?: Partial<Record<"top" | "left" | "bottom" | "right", Side>>;
  style: {
    font: string;
    size: number;
    bold?: boolean;
    italic?: boolean;
    underline?: boolean;
    strike?: boolean;
    color?: string;
    fill?: string;
    h: string;
    v: string;
    wrap?: boolean;
    shrink?: boolean;
    indent?: number;
  };
};

type Drawing = { x: number; y: number; w: number; h: number } & (
  | {
      kind: "shape";
      text: string;
      size: number;
      bold: boolean;
      color: string | null;
      outline: string | null;
      align: string;
      fill: string | null;
      border: string | null;
    }
  | { kind: "picture"; src: string }
);

export type SheetPreview = {
  sheet: string;
  first_col: string;
  first_row: number;
  cols: number[];
  rows: number[];
  cells: SheetCell[];
  drawings: Drawing[];
  gridlines: boolean;
  zoom: number;
};

export function useExcelPreview(billId: number, enabled: boolean) {
  return useQuery({
    queryKey: ["bills", "excel-preview", billId],
    queryFn: () => api<SheetPreview>(`/bills/${billId}/excel-preview`),
    enabled,
  });
}

const HEADER_W = 40;
const HEADER_H = 20;
const PAGE_MARGIN = 28; // white margin around the printed-page view
const GRID = "1px solid #d9d9d9";

const BORDER: Record<string, string> = {
  thin: "1px solid",
  hair: "1px solid",
  dotted: "1px dotted",
  dashed: "1px dashed",
  dashDot: "1px dashed",
  dashDotDot: "1px dashed",
  medium: "2px solid",
  mediumDashed: "2px dashed",
  mediumDashDot: "2px dashed",
  mediumDashDotDot: "2px dashed",
  slantDashDot: "2px dashed",
  thick: "3px solid",
  double: "3px double",
};

function columnName(index: number) {
  let name = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) {
    name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  }
  return name;
}

function columnIndex(name: string) {
  return [...name].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0) - 1;
}

const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

function border(side: Side | undefined, grid: boolean) {
  if (side) return `${BORDER[side[0]] ?? "1px solid"} ${side[1]}`;
  return grid ? GRID : "none";
}

function Sheet({ data, excel }: { data: SheetPreview; excel: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const grid = excel && data.gridlines;
  const firstCol = columnIndex(data.first_col);

  const { byPos, covered } = useMemo(() => {
    const byPos = new Map<string, SheetCell>();
    const covered = new Set<string>();
    for (const cell of data.cells) {
      byPos.set(`${cell.r}:${cell.c}`, cell);
      for (let r = cell.r; r < cell.r + (cell.rowspan ?? 1); r++)
        for (let c = cell.c; c < cell.c + (cell.colspan ?? 1); c++)
          if (r !== cell.r || c !== cell.c) covered.add(`${r}:${c}`);
    }
    return { byPos, covered };
  }, [data]);

  // Excel shrinks "shrink to fit" text and shows #### for numbers that don't fit.
  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return;
    for (const box of root.querySelectorAll<HTMLElement>("[data-fit]")) {
      const text = box.firstElementChild as HTMLElement | null;
      if (!text) continue;
      text.style.fontSize = "";
      box.removeAttribute("data-overflow");
      const room = box.clientWidth;
      if (text.scrollWidth <= room || room === 0) continue;
      if (box.dataset.fit === "shrink") text.style.fontSize = `${(100 * room) / text.scrollWidth}%`;
      else box.setAttribute("data-overflow", "");
    }
    // Text running over empty cells hides the gridlines under it (but not real borders).
    for (const td of root.querySelectorAll<HTMLElement>("td[data-hidden-grid]")) {
      td.style.borderLeftColor = td.style.borderRightColor = "";
      td.removeAttribute("data-hidden-grid");
    }
    if (!grid) return;
    for (const box of root.querySelectorAll<HTMLElement>("[data-run]")) {
      const text = box.firstElementChild as HTMLElement | null;
      let cell = box.parentElement;
      if (!text || !cell) continue;
      const end = text.getBoundingClientRect().right;
      for (let next = cell.nextElementSibling as HTMLElement | null; next; next = next.nextElementSibling as HTMLElement | null) {
        if (next.getBoundingClientRect().left >= end - 1) break;
        if (cell.dataset.rb || next.dataset.lb) break;
        cell.style.borderRightColor = "transparent";
        next.style.borderLeftColor = "transparent";
        cell.setAttribute("data-hidden-grid", "");
        next.setAttribute("data-hidden-grid", "");
        cell = next;
      }
    }
  }, [data, excel, grid]);

  // How far left-aligned text may run over empty cells to its right (as in Excel).
  const overflowRoom = (cell: SheetCell) => {
    let room = data.cols[cell.c];
    for (let c = cell.c + 1; c < data.cols.length; c++) {
      const key = `${cell.r}:${c}`;
      if (covered.has(key) || byPos.get(key)?.text) break;
      room += data.cols[c];
    }
    return room;
  };

  const width = sum(data.cols) + (excel ? HEADER_W : 0);
  const height = sum(data.rows) + (excel ? HEADER_H : 0);

  return (
    <div ref={ref} className="relative bg-white" style={{ width, height }}>
      <table
        className="absolute top-0 left-0 border-collapse"
        style={{ tableLayout: "fixed", width, fontFamily: "Calibri, Carlito, Arial, sans-serif" }}
      >
        <colgroup>
          {excel && <col style={{ width: HEADER_W }} />}
          {data.cols.map((w, i) => (
            <col key={i} style={{ width: w }} />
          ))}
        </colgroup>
        <tbody>
          {excel && (
            <tr style={{ height: HEADER_H }}>
              <td className="excel-head" />
              {data.cols.map((w, i) => (
                <td key={i} className="excel-head text-center">
                  {w > 0 ? columnName(firstCol + i) : ""}
                </td>
              ))}
            </tr>
          )}
          {data.rows.map((h, r) => (
            <tr key={r} style={{ height: h }}>
              {excel && <td className="excel-head text-center">{h > 0 ? data.first_row + r : ""}</td>}
              {data.cols.map((_, c) => {
                const key = `${r}:${c}`;
                if (covered.has(key)) return null;
                const cell = byPos.get(key);
                if (!cell) return <td key={c} style={{ border: grid ? GRID : "none", padding: 0 }} />;
                const s = cell.style;
                const rowspan = cell.rowspan ?? 1;
                const colspan = cell.colspan ?? 1;
                const boxHeight = sum(data.rows.slice(r, r + rowspan));
                const boxWidth = sum(data.cols.slice(c, c + colspan));
                const runs = !!cell.text && !s.wrap && !s.shrink && cell.kind === "s" && s.h === "left" && colspan === 1;
                const fit = cell.kind === "n" || cell.kind === "d" ? (s.shrink ? "shrink" : "hash") : s.shrink ? "shrink" : undefined;
                const tdStyle: CSSProperties = {
                  padding: 0,
                  borderTop: border(cell.borders?.top, grid),
                  borderLeft: border(cell.borders?.left, grid),
                  borderBottom: border(cell.borders?.bottom, grid),
                  borderRight: border(cell.borders?.right, grid),
                  background: s.fill,
                  overflow: runs ? "visible" : "hidden",
                };
                const boxStyle: CSSProperties = {
                  height: boxHeight - 1,
                  width: runs ? overflowRoom(cell) - 4 : boxWidth - 4,
                  display: "flex",
                  alignItems: s.v === "top" ? "flex-start" : s.v === "middle" ? "center" : "flex-end",
                  justifyContent: s.h === "center" ? "center" : s.h === "right" ? "flex-end" : "flex-start",
                  textAlign: s.h === "center" ? "center" : s.h === "right" ? "right" : s.h === "justify" ? "justify" : "left",
                  padding: `0 2px 0 ${2 + (s.indent ?? 0) * 9}px`,
                  overflow: "hidden",
                  whiteSpace: s.wrap ? "pre-wrap" : "pre",
                  fontFamily: `"${s.font}", Calibri, Carlito, Arial, sans-serif`,
                  fontSize: `${s.size}pt`,
                  fontWeight: s.bold ? 700 : 400,
                  fontStyle: s.italic ? "italic" : undefined,
                  textDecoration: [s.underline && "underline", s.strike && "line-through"].filter(Boolean).join(" ") || undefined,
                  color: s.color ?? "#000",
                  lineHeight: 1.2,
                  position: runs ? "relative" : undefined,
                };
                return (
                  <td
                    key={c}
                    rowSpan={rowspan > 1 ? rowspan : undefined}
                    colSpan={colspan > 1 ? colspan : undefined}
                    style={tdStyle}
                    data-lb={cell.borders?.left ? "1" : undefined}
                    data-rb={cell.borders?.right ? "1" : undefined}
                  >
                    <div style={boxStyle} data-fit={fit} data-run={runs ? "1" : undefined} className="excel-cell">
                      <span>{cell.text}</span>
                      {fit === "hash" && <span className="excel-hash">{"#".repeat(40)}</span>}
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>

      {data.drawings.map((d, i) => {
        const pos: CSSProperties = {
          position: "absolute",
          left: d.x + (excel ? HEADER_W : 0),
          top: d.y + (excel ? HEADER_H : 0),
          width: d.w,
          height: d.h,
        };
        if (d.kind === "picture") return <img key={i} src={d.src} alt="" style={pos} />;
        return (
          <div
            key={i}
            style={{
              ...pos,
              padding: "5px 10px",
              background: d.fill ?? undefined,
              border: d.border ? `1px solid ${d.border}` : undefined,
              textAlign: d.align === "ctr" ? "center" : d.align === "r" ? "right" : "left",
              fontFamily: "Calibri, Carlito, Arial, sans-serif",
              fontSize: `${d.size}pt`,
              fontWeight: d.bold ? 700 : 400,
              color: d.color ?? "#000",
              WebkitTextStroke: d.outline ? `1px ${d.outline}` : undefined,
              lineHeight: 1.2,
              whiteSpace: "pre-wrap",
            }}
          >
            {d.text}
          </div>
        );
      })}
    </div>
  );
}

export function ExcelPreviewDialog({
  billId,
  title,
  onClose,
}: {
  billId: number;
  title: string;
  onClose: () => void;
}) {
  const preview = useExcelPreview(billId, true);
  const [excel, setExcel] = useState(true);
  const [zoom, setZoom] = useState<number | null>(null); // null = fit to the window
  const area = useRef<HTMLDivElement>(null);
  const [areaWidth, setAreaWidth] = useState(0);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);

  useLayoutEffect(() => {
    const el = area.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setAreaWidth(el.clientWidth));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const data = preview.data;
  const sheetWidth = data ? sum(data.cols) + (excel ? HEADER_W : 2 * PAGE_MARGIN) : 1;
  const fit = areaWidth ? Math.min(1.5, (areaWidth - 48) / sheetWidth) : 1;
  const scale = zoom ?? fit;
  const step = (delta: number) => setZoom(Math.min(2, Math.max(0.3, Math.round((scale + delta) * 10) / 10)));

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-slate-900/70" role="dialog" aria-modal aria-label={title}>
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-300 bg-white px-4 py-2.5">
        <h2 className="mr-auto text-[17px] font-semibold text-slate-900">{title}</h2>
        <div className="flex rounded-lg border border-slate-300 p-0.5 text-sm font-medium" role="group" aria-label="View">
          {[
            [true, "Excel view"],
            [false, "Printed page"],
          ].map(([value, label]) => (
            <button
              key={String(value)}
              type="button"
              onClick={() => setExcel(value as boolean)}
              className={`rounded-md px-3 py-1.5 ${excel === value ? "bg-brand-700 text-white" : "text-slate-700 hover:bg-slate-100"}`}
            >
              {label as string}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1 text-sm">
          <button type="button" onClick={() => step(-0.1)} className="rounded-md p-1.5 hover:bg-slate-100" aria-label="Zoom out">
            <Minus className="size-4" />
          </button>
          <button
            type="button"
            onClick={() => setZoom(null)}
            className="w-16 rounded-md py-1 text-center font-medium hover:bg-slate-100"
            title="Fit to window"
          >
            {Math.round(scale * 100)}%
          </button>
          <button type="button" onClick={() => step(0.1)} className="rounded-md p-1.5 hover:bg-slate-100" aria-label="Zoom in">
            <Plus className="size-4" />
          </button>
        </div>
        <a href={excelUrl(billId)} download className={buttonClasses("secondary")}>
          <Download className="size-4" aria-hidden /> Download
        </a>
        <button type="button" onClick={onClose} className="rounded-md p-2 text-slate-600 hover:bg-slate-100" aria-label="Close preview">
          <X className="size-5" />
        </button>
      </div>

      <div ref={area} className={`flex-1 overflow-auto p-6 ${excel ? "bg-slate-200" : "bg-slate-500/60"}`}>
        {preview.isPending ? (
          <FullPageSpinner />
        ) : preview.isError ? (
          <div className="mx-auto max-w-md">
            <Alert tone="error">{errorMessage(preview.error)}</Alert>
          </div>
        ) : (
          data && (
            <div
              className={`mx-auto w-fit ${excel ? "shadow" : "shadow-xl"}`}
              style={{ zoom: scale, padding: excel ? 0 : PAGE_MARGIN, background: "white" }}
            >
              <Sheet data={data} excel={excel} />
              {excel && (
                <div className="flex border-t border-slate-300 bg-slate-100 text-xs">
                  <span className="border-x border-slate-300 bg-white px-4 py-1 font-semibold text-emerald-700">
                    {data.sheet}
                  </span>
                </div>
              )}
            </div>
          )
        )}
      </div>
    </div>
  );
}
