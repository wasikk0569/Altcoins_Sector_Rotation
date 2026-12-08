export type Row = Record<string, string | number | null | string[]>;
export type Result = {
  observed_at: string;
  snapshot: string | null;
  warnings: string[];
  data: Record<string, unknown>;
};
export type Metadata = {
  observations: string[];
  snapshots: string[];
  latest: string | null;
  config: Record<string, unknown>;
  config_sha256: string;
  warnings: string[];
  datasets: { name: string; available: boolean; rows: number | null }[];
};
export async function get<T>(path: string): Promise<T> {
  const r = await fetch("/api/" + path);
  if (!r.ok) {
    const e = await r.json();
    throw new Error(
      typeof e.detail === "string" ? e.detail : JSON.stringify(e.detail),
    );
  }
  // Canonical UTC precision across typed API rows and raw supplementary exports.
  return JSON.parse(await r.text(), (_key, value: unknown) =>
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/.test(
      value,
    )
      ? new Date(value).toISOString()
      : value,
  ) as T;
}
export const rows = (r: Result | undefined, key: string): Row[] =>
  (r?.data[key] as Row[]) || [];
export const num = (v: unknown): number | null =>
  typeof v === "number" && Number.isFinite(v) ? v : null;
export function fmt(v: unknown, unit = "number"): string {
  const n = num(v);
  if (n === null) return "N/A";
  if (unit === "percent") return (n * 100).toFixed(2) + "%";
  if (unit === "pp") return (n * 100).toFixed(2) + " pp";
  if (unit === "decimal") return n.toFixed(3);
  if (unit === "volume")
    return (
      Intl.NumberFormat("en", {
        notation: "compact",
        maximumFractionDigits: 2,
      }).format(n) + " USDT"
    );
  return n.toLocaleString("en", { maximumFractionDigits: 2 });
}
export const date = (v: unknown) =>
  typeof v === "string" ? v.slice(0, 10) : "N/A";
