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

type Run = {
  text: string;
  font?: string;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  color?: string;
};

type SheetCell = {
  r: number;
  c: number;
  text: string;
  runs?: Run[]; // parts of the cell in different fonts (e.g. plain + bold)
  note?: string; // a cell note: Excel marks the cell with a red corner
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
  sheets?: string[]; // every visible sheet tab, in order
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
const GRID_COLOR = "#d4d4d4";
const FONT_STACK = "Calibri, Carlito, Arial, sans-serif";

/** Excel border style -> [line width in px, CSS style]. */
const BORDER: Record<string, [number, string]> = {
  hair: [1, "solid"],
  thin: [1, "solid"],
  dotted: [1, "dotted"],
  dashed: [1, "dashed"],
  dashDot: [1, "dashed"],
  dashDotDot: [1, "dashed"],
  medium: [2, "solid"],
  mediumDashed: [2, "dashed"],
  mediumDashDot: [2, "dashed"],
  mediumDashDotDot: [2, "dashed"],
  slantDashDot: [2, "dashed"],
  thick: [3, "solid"],
  double: [3, "double"],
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

/** Start of each column/row in pixels, plus the total at the end. */
function edges(sizes: number[]) {
  const out = [0];
  for (const size of sizes) out.push(out[out.length - 1] + size);
  return out;
}

/**
 * Drawn in layers like Excel: gridlines, then cells (whose text hides the gridlines under
 * it), then real borders on top, then shapes and pictures. Every cell is placed at its
 * exact pixel position, so thick borders never push rows down.
 */
function Sheet({ data, excel }: { data: SheetPreview; excel: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const grid = excel && data.gridlines;
  const firstCol = columnIndex(data.first_col);
  const ox = excel ? HEADER_W : 0;
  const oy = excel ? HEADER_H : 0;
  const xs = useMemo(() => edges(data.cols), [data]);
  const ys = useMemo(() => edges(data.rows), [data]);

  const filled = useMemo(() => {
    const taken = new Set<string>();
    for (const cell of data.cells) {
      for (let r = cell.r; r < cell.r + (cell.rowspan ?? 1); r++)
        for (let c = cell.c; c < cell.c + (cell.colspan ?? 1); c++)
          if (cell.text || r !== cell.r || c !== cell.c) taken.add(`${r}:${c}`);
    }
    return taken;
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
      const room = box.clientWidth - 4;
      if (text.scrollWidth <= room || room <= 0) continue;
      if (box.dataset.fit === "shrink") text.style.fontSize = `${(100 * room) / text.scrollWidth}%`;
      else box.setAttribute("data-overflow", "");
    }
    // Wrapped text taller than its cell: Excel shows it from the first line, whatever the
    // vertical alignment (checked against Excel's own output).
    for (const box of root.querySelectorAll<HTMLElement>("[data-wrap]")) {
      const holder = box.firstElementChild as HTMLElement | null;
      const text = holder?.firstElementChild as HTMLElement | null;
      if (!holder || !text) continue;
      holder.style.alignItems = holder.dataset.align ?? ""; // the cell's own vertical alignment
      if (text.offsetHeight > box.clientHeight) holder.style.alignItems = "flex-start";
    }
  }, [data, excel]);

  /** Right edge that left-aligned text may run to: over empty cells, as in Excel. */
  const runEnd = (cell: SheetCell) => {
    let c = cell.c + 1;
    while (c < data.cols.length && !filled.has(`${cell.r}:${c}`)) c++;
    return xs[c];
  };

  const width = xs[xs.length - 1] + ox;
  const height = ys[ys.length - 1] + oy;

  const lines: React.ReactNode[] = [];
  const line = (key: string, side: Side, x1: number, y1: number, x2: number, y2: number) => {
    const [w, style] = BORDER[side[0]] ?? [1, "solid"];
    const before = Math.ceil(w / 2); // centred on Excel's grid line (last pixel of the cell)
    const horizontal = y1 === y2;
    lines.push(
      <div
        key={key}
        style={{
          position: "absolute",
          left: ox + (horizontal ? x1 - before : x1 - before),
          top: oy + (horizontal ? y1 - before : y1 - before),
          width: horizontal ? x2 - x1 + w : 0,
          height: horizontal ? 0 : y2 - y1 + w,
          [horizontal ? "borderTop" : "borderLeft"]: `${w}px ${style} ${side[1]}`,
        }}
      />,
    );
  };

  return (
    <div
      ref={ref}
      className="paper relative overflow-hidden bg-white"
      style={{ width, height, fontFamily: FONT_STACK, color: "#000" }}
    >
      {/* gridlines: the last pixel of every column and row */}
      {grid &&
        xs.slice(1).map((x, i) => (
          <div key={`gx${i}`} className="absolute" style={{ left: ox + x - 1, top: oy, width: 1, height: height - oy, background: GRID_COLOR }} />
        ))}
      {grid &&
        ys.slice(1).map((y, i) => (
          <div key={`gy${i}`} className="absolute" style={{ left: ox, top: oy + y - 1, width: width - ox, height: 1, background: GRID_COLOR }} />
        ))}

      {/* cells */}
      {data.cells.map((cell) => {
        const s = cell.style;
        const x = xs[cell.c];
        const y = ys[cell.r];
        const w = xs[cell.c + (cell.colspan ?? 1)] - x;
        const h = ys[cell.r + (cell.rowspan ?? 1)] - y;
        if (w <= 0 || h <= 0) return null; // hidden rows/columns (e.g. rows 50-54 of the bill)
        const merged = (cell.colspan ?? 1) > 1 || (cell.rowspan ?? 1) > 1;
        const runs = !!cell.text && !s.wrap && !s.shrink && cell.kind === "s" && s.h === "left" && !merged;
        const fit = cell.kind === "n" || cell.kind === "d" ? (s.shrink ? "shrink" : "hash") : s.shrink ? "shrink" : undefined;
        const boxWidth = runs ? runEnd(cell) - x : w;
        // A merged area hides the gridlines inside it (but keeps its own outer edge).
        const background = s.fill ?? (merged && grid ? "#fff" : undefined);
        return (
          <div
            key={`${cell.r}:${cell.c}`}
            data-fit={fit}
            data-wrap={s.wrap ? "" : undefined}
            title={cell.note || undefined}
            className="excel-cell absolute flex"
            style={{
              left: ox + x,
              top: oy + y,
              width: boxWidth - (background && !runs ? 1 : 0),
              height: h - 1,
              background,
              overflow: "hidden",
              alignItems: s.v === "top" ? "flex-start" : s.v === "middle" ? "center" : "flex-end",
              justifyContent: s.h === "center" ? "center" : s.h === "right" ? "flex-end" : "flex-start",
              textAlign: s.h === "center" ? "center" : s.h === "right" ? "right" : s.h === "justify" ? "justify" : "left",
              // Excel indents from the side the text is aligned to.
              padding:
                s.h === "right"
                  ? `0 ${2 + (s.indent ?? 0) * 9}px 1px 2px`
                  : `0 2px 1px ${2 + (s.indent ?? 0) * 9}px`,
              whiteSpace: s.wrap ? "pre-wrap" : "pre",
              fontFamily: `"${s.font}", ${FONT_STACK}`,
              fontSize: `${s.size}pt`,
              fontWeight: s.bold ? 700 : 400,
              fontStyle: s.italic ? "italic" : undefined,
              textDecoration: [s.underline && "underline", s.strike && "line-through"].filter(Boolean).join(" ") || undefined,
              color: s.color,
              lineHeight: 1.2,
            }}
          >
            {/* text hides the gridlines it runs over */}
            <span
              data-align={s.v === "top" ? "flex-start" : s.v === "middle" ? "center" : "flex-end"}
              style={{
                display: "flex",
                alignSelf: "stretch",
                width: s.wrap ? "100%" : undefined,
                justifyContent: s.h === "center" ? "center" : s.h === "right" ? "flex-end" : "flex-start",
                alignItems: s.v === "top" ? "flex-start" : s.v === "middle" ? "center" : "flex-end",
                background: grid && cell.text && !s.fill ? "#fff" : undefined,
              }}
            >
              <span>
                {cell.runs
                  ? cell.runs.map((run, i) => (
                      <span
                        key={i}
                        style={{
                          fontFamily: run.font ? `"${run.font}", ${FONT_STACK}` : undefined,
                          fontSize: run.size ? `${run.size}pt` : undefined,
                          fontWeight: run.bold === undefined ? undefined : run.bold ? 700 : 400,
                          fontStyle: run.italic === undefined ? undefined : run.italic ? "italic" : "normal",
                          textDecoration:
                            run.underline === undefined && run.strike === undefined
                              ? undefined
                              : [run.underline && "underline", run.strike && "line-through"].filter(Boolean).join(" ") || "none",
                          color: run.color,
                        }}
                      >
                        {run.text}
                      </span>
                    ))
                  : cell.text}
              </span>
            </span>
            {fit === "hash" && <span className="excel-hash">{"#".repeat(40)}</span>}
            {cell.note !== undefined && (
              <span
                aria-hidden
                style={{
                  position: "absolute",
                  top: 0,
                  right: 0,
                  borderLeft: "6px solid transparent",
                  borderTop: "6px solid #c00000",
                }}
              />
            )}
          </div>
        );
      })}

      {/* real borders, on top of text like in Excel */}
      {data.cells.map((cell) => {
        const b = cell.borders;
        if (!b) return null;
        const x1 = xs[cell.c];
        const y1 = ys[cell.r];
        const x2 = xs[cell.c + (cell.colspan ?? 1)];
        const y2 = ys[cell.r + (cell.rowspan ?? 1)];
        const k = `${cell.r}:${cell.c}`;
        if (b.top) line(`t${k}`, b.top, x1, y1, x2, y1);
        if (b.bottom) line(`b${k}`, b.bottom, x1, y2, x2, y2);
        if (b.left) line(`l${k}`, b.left, x1, y1, x1, y2);
        if (b.right) line(`r${k}`, b.right, x2, y1, x2, y2);
        return null;
      })}
      {lines}

      {/* column letters and row numbers */}
      {excel && (
        <>
          <div className="excel-head absolute" style={{ left: 0, top: 0, width: HEADER_W, height: HEADER_H }} />
          {data.cols.map((w, i) =>
            w > 0 ? (
              <div key={`hc${i}`} className="excel-head absolute flex items-center justify-center" style={{ left: ox + xs[i], top: 0, width: w, height: HEADER_H }}>
                {columnName(firstCol + i)}
              </div>
            ) : null,
          )}
          {data.rows.map((h, i) =>
            h > 0 ? (
              <div key={`hr${i}`} className="excel-head absolute flex items-center justify-center" style={{ left: 0, top: oy + ys[i], width: HEADER_W, height: h }}>
                {data.first_row + i}
              </div>
            ) : null,
          )}
        </>
      )}

      {data.drawings.map((d, i) => {
        const pos: CSSProperties = { position: "absolute", left: ox + d.x, top: oy + d.y, width: d.w, height: d.h };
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
                <div className="paper flex border-t border-slate-300 bg-slate-100 text-xs">
                  {(data.sheets ?? [data.sheet]).map((name) =>
                    name === data.sheet ? (
                      <span key={name} className="border-x border-slate-300 bg-white px-4 py-1 font-semibold text-emerald-700">
                        {name}
                      </span>
                    ) : (
                      <span key={name} className="border-r border-slate-300 px-4 py-1 text-slate-600">
                        {name}
                      </span>
                    ),
                  )}
                </div>
              )}
            </div>
          )
        )}
      </div>
    </div>
  );
}
