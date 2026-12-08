import { useMemo, useState } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  flexRender,
  type SortingState,
} from "@tanstack/react-table";
import ReactECharts from "echarts-for-react";
import { ArrowDownUp, Search } from "lucide-react";
import { Row, fmt, num } from "./api";
export const colors = [
  "#43dfb7",
  "#6a9fff",
  "#c8a4ff",
  "#f4bd6b",
  "#ef7692",
  "#71c7dd",
  "#c0d978",
  "#ff966b",
];
export function Notice({ text }: { text: string }) {
  return (
    <div className="notice" role="status">
      {text}
    </div>
  );
}
export function Loading() {
  return (
    <div className="loading" aria-live="polite">
      <div />
      <div />
      <div />
      <p>Reading analytical outputs…</p>
    </div>
  );
}
export function Panel({
  title,
  subtitle,
  children,
  wide = false,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  wide?: boolean;
}) {
  return (
    <section className={"panel " + (wide ? "wide" : "")}>
      <div className="panel-heading">
        <h3>{title}</h3>
        {subtitle && <span>{subtitle}</span>}
      </div>
      {children}
    </section>
  );
}
export function KPI({
  title,
  value,
  unit,
  detail,
  values = [],
}: {
  title: string;
  value: unknown;
  unit?: string;
  detail?: string;
  values?: unknown[];
}) {
  const pts = values.map(num).filter((x): x is number => x !== null);
  const lo = Math.min(...pts),
    hi = Math.max(...pts);
  return (
    <div className="kpi" title={detail}>
      <div className="eyebrow">{title}</div>
      <strong
        className={
          unit === "percent" && num(value) !== null
            ? Number(value) < 0
              ? "negative"
              : "positive"
            : ""
        }
      >
        {fmt(value, unit)}
      </strong>
      {pts.length > 1 && (
        <svg
          viewBox="0 0 120 30"
          className="spark"
          aria-label={`${title} recent history`}
        >
          <polyline
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            points={pts
              .map(
                (v, i) =>
                  `${(i / (pts.length - 1)) * 120},${28 - ((v - lo) / (hi - lo || 1)) * 26}`,
              )
              .join(" ")}
          />
        </svg>
      )}
      <small>{detail}</small>
    </div>
  );
}
export type Col = { key: string; label: string; unit?: string };
export function Table({
  data,
  columns,
  onSelect,
}: {
  data: Row[];
  columns: Col[];
  onSelect?: (r: Row) => void;
}) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [filter, setFilter] = useState("");
  const cols = useMemo(
    () =>
      columns.map((c) => ({
        accessorKey: c.key,
        header: c.label,
        cell: ({ getValue }: { getValue: () => unknown }) => {
          const v = getValue();
          return typeof v === "number" ? (
            <span
              className={
                c.unit === "percent" || c.unit === "pp"
                  ? v < 0
                    ? "negative"
                    : "positive"
                  : ""
              }
            >
              {fmt(v, c.unit)}
            </span>
          ) : Array.isArray(v) ? (
            v.join(", ")
          ) : v === null || v === undefined ? (
            "N/A"
          ) : (
            String(v)
          );
        },
      })),
    [columns],
  );
  const table = useReactTable({
    data,
    columns: cols,
    state: { sorting, globalFilter: filter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });
  return (
    <>
      <label className="search">
        <Search size={15} />
        <input
          aria-label="Search table"
          placeholder="Search identities, assets, events…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        <span>{table.getRowModel().rows.length} rows</span>
      </label>
      <div className="table-scroll">
        <table>
          <thead>
            {table.getHeaderGroups().map((g) => (
              <tr key={g.id}>
                {g.headers.map((h) => (
                  <th key={h.id}>
                    <button onClick={h.column.getToggleSortingHandler()}>
                      {flexRender(h.column.columnDef.header, h.getContext())}
                      <ArrowDownUp size={11} />
                      {h.column.getIsSorted() === "asc"
                        ? " ↑"
                        : h.column.getIsSorted() === "desc"
                          ? " ↓"
                          : ""}
                    </button>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((r) => (
              <tr
                key={r.id}
                className={onSelect ? "selectable" : ""}
                onClick={() => onSelect?.(r.original)}
              >
                {r.getVisibleCells().map((c, i) => (
                  <td key={c.id}>
                    {i === 0 && onSelect ? (
                      <button
                        className="text-button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelect(r.original);
                        }}
                      >
                        {flexRender(c.column.columnDef.cell, c.getContext())}
                      </button>
                    ) : (
                      flexRender(c.column.columnDef.cell, c.getContext())
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {!data.length && (
          <div className="empty">
            No observations available for this selection.
          </div>
        )}
      </div>
    </>
  );
}
export function Chart({
  option,
  height = 285,
}: {
  option: Record<string, unknown>;
  height?: number;
}) {
  return (
    <ReactECharts
      style={{ height }}
      notMerge
      option={{
        backgroundColor: "transparent",
        color: colors,
        textStyle: {
          color: "#95a4b9",
          fontFamily: "Inter, Segoe UI, sans-serif",
        },
        animation: false,
        useUTC: true,
        aria: { enabled: true },
        tooltip: {
          trigger: "axis",
          backgroundColor: "#172332",
          borderColor: "#344458",
          textStyle: { color: "#e4edf7" },
        },
        grid: { left: 55, right: 22, top: 40, bottom: 50 },
        legend: { textStyle: { color: "#a7b5c8" }, type: "scroll" },
        ...option,
      }}
    />
  );
}
export function Lines({
  data,
  series,
  time = "timestamp",
  unit = "number",
  step = false,
}: {
  data: Row[];
  series: { key: string; name: string }[];
  time?: string;
  unit?: string;
  step?: boolean;
}) {
  return (
    <Chart
      option={{
        xAxis: {
          type: "time",
          axisLine: { lineStyle: { color: "#283548" } },
          splitLine: { show: false },
        },
        yAxis: {
          type: "value",
          scale: true,
          axisLabel: {
            formatter: (v: number) =>
              unit === "percent" ? (v * 100).toFixed(0) + "%" : v.toFixed(1),
          },
          splitLine: { lineStyle: { color: "#1d2939" } },
        },
        dataZoom: [
          { type: "inside" },
          { type: "slider", height: 14, bottom: 5, borderColor: "#253345" },
        ],
        series: series.map((s) => ({
          name: s.name,
          type: "line",
          showSymbol: false,
          connectNulls: false,
          step: step ? "end" : false,
          lineStyle: { width: 1.7 },
          data: data.flatMap((r, i) => {
            const cadence = time === "as_of" ? 604800000 : 14400000;
            const t = Date.parse(String(r[time]));
            const previous = i ? Date.parse(String(data[i - 1][time])) : t;
            return t - previous > cadence
              ? [
                  [new Date(previous + cadence).toISOString(), null],
                  [r[time], num(r[s.key])],
                ]
              : [[r[time], num(r[s.key])]];
          }),
        })),
      }}
    />
  );
}
export function Heatmap({
  x,
  y,
  values,
  percent = false,
}: {
  x: string[];
  y: string[];
  values: (number | null)[][];
  percent?: boolean;
}) {
  if (!x.length || !y.length)
    return <div className="empty">No matrix available.</div>;
  return (
    <Chart
      height={Math.min(620, Math.max(300, y.length * 28 + 90))}
      option={{
        tooltip: {
          trigger: "item",
          formatter: (p: { data: [number, number, number] }) =>
            `${y[p.data[1]]} / ${x[p.data[0]]}: ${fmt(p.data[2], percent ? "percent" : "decimal")}`,
        },
        grid: { left: 85, right: 25, top: 20, bottom: 80 },
        xAxis: {
          type: "category",
          data: x,
          axisLabel: { rotate: x.length > 12 ? 60 : 0 },
        },
        yAxis: { type: "category", data: y },
        visualMap: {
          min: percent ? -0.3 : -1,
          max: percent ? 0.3 : 1,
          calculable: true,
          orient: "horizontal",
          left: "center",
          bottom: 0,
          inRange: { color: ["#a93d56", "#172435", "#32c8a3"] },
          textStyle: { color: "#9bacc1" },
        },
        series: [
          {
            type: "heatmap",
            data: values.flatMap((row, j) =>
              row.flatMap((v, i) => (v === null ? [] : [[i, j, v]])),
            ),
            label: {
              show: x.length < 9 && y.length < 18,
              formatter: (p: { data: number[] }) =>
                fmt(p.data[2], percent ? "percent" : "decimal"),
            },
            emphasis: { itemStyle: { borderColor: "#e4f2ff", borderWidth: 1 } },
          },
        ],
      }}
    />
  );
}
