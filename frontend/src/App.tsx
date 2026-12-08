import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Network,
  ChartNoAxesCombined,
  RefreshCw,
  Info,
  ChevronRight,
  Database,
  PanelLeftClose,
} from "lucide-react";
import { get, Metadata, Result, Row, rows, fmt, num, date } from "./api";
import {
  Panel,
  KPI,
  Notice,
  Loading,
  Table,
  Lines,
  Heatmap,
  Chart,
  colors,
} from "./components";

const horizons = ["1d", "3d", "7d", "14d", "30d", "90d"];
const request = (path: string, at: string, extra = "") =>
  `${path}?at=${encodeURIComponent(at)}${extra}`;
function Warnings({ r }: { r?: Result }) {
  return (
    <>
      {r?.warnings.map((w) => (
        <Notice key={w} text={w} />
      ))}
    </>
  );
}
function ErrorState({ error }: { error: Error | null }) {
  return error ? (
    <div role="alert" className="error">
      {error.message}
    </div>
  ) : null;
}

function Market({
  at,
  horizon,
  days,
}: {
  at: string;
  horizon: string;
  days: number;
}) {
  const q = useQuery({
    queryKey: ["market", at, days],
    queryFn: () => get<Result>(request("market", at, `&days=${days}`)),
  });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const h = rows(q.data, "history"),
    structures = rows(q.data, "structure"),
    c = q.data.data.current as Row,
    s = structures.at(-1);
  const freshStructure =
    s &&
    q.data.snapshot &&
    Date.parse(q.data.snapshot) === Date.parse(String(s.as_of));
  return (
    <>
      <Warnings r={q.data} />
      <div className="kpis">
        <KPI
          title={`Bitcoin · ${horizon}`}
          value={c[`btc_${horizon}`]}
          unit="percent"
          detail="Compounded raw return"
          values={h.slice(-42).map((r) => r.btc_index)}
        />
        <KPI
          title={`ALT market · ${horizon}`}
          value={c[`alt_${horizon}`]}
          unit="percent"
          detail="Equal-weight eligible altcoins"
          values={h.slice(-42).map((r) => r.alt_index)}
        />
        <KPI
          title="Market breadth"
          value={c.breadth}
          unit="percent"
          detail="Altcoins with positive trailing 24h return"
        />
        <KPI
          title="Quote volume · 24h"
          value={c.quote_volume_24h}
          unit="volume"
          detail="Eligible market including BTC"
        />
      </div>
      <div className="grid">
        <Panel
          title="Market trajectory"
          subtitle="Raw performance indices · 4h observations"
          wide
        >
          <Lines
            data={h}
            time="open_time"
            series={[
              { key: "btc_index", name: "Bitcoin" },
              { key: "alt_index", name: "Equal-weight ALT" },
            ]}
          />
        </Panel>
        <Panel title="Participation" subtitle="Breadth · trailing 24h">
          <Lines
            data={h}
            time="open_time"
            unit="percent"
            series={[{ key: "breadth", name: "Positive ALT returns" }]}
          />
        </Panel>
        <Panel
          title="Realized volatility"
          subtitle="30-day rolling · annualized"
        >
          <Lines
            data={h}
            time="open_time"
            unit="percent"
            series={[
              { key: "btc_vol_30d", name: "BTC volatility" },
              { key: "alt_vol_30d", name: "ALT volatility" },
            ]}
          />
        </Panel>
      </div>
      <div className="kpis">
        <KPI
          title="Eligible altcoins"
          value={c.n_assets}
          detail="Point-in-time universe"
        />
        <KPI
          title="Return coverage"
          value={c.return_coverage}
          unit="percent"
          detail="Eligible assets with observed returns"
        />
        <KPI title="Volume coverage" value={c.volume_coverage} unit="percent" />
        <KPI
          title="Relative volume"
          value={c.relative_volume}
          unit="decimal"
          detail="Ratio to notebook rolling baseline"
        />
      </div>
      <div className="grid">
        <Panel
          title="Trading activity"
          subtitle="Trailing 24h quote volume · USDT"
        >
          <Lines
            data={h}
            time="open_time"
            series={[{ key: "quote_volume_24h", name: "Quote volume" }]}
          />
        </Panel>
        <Panel
          title="Relative trading activity"
          subtitle="Volume / trailing baseline"
        >
          <Lines
            data={h}
            time="open_time"
            series={[{ key: "relative_volume", name: "Relative volume" }]}
          />
        </Panel>
        <Panel
          title="Aggressive flow"
          subtitle="(2 × taker-buy quote volume − total) / total"
        >
          <Lines
            data={h}
            time="open_time"
            unit="percent"
            series={[
              { key: "taker_buy_imbalance", name: "Taker-buy imbalance" },
            ]}
          />
        </Panel>
        <Panel
          title="Cross-sectional dispersion"
          subtitle="Standard deviation of trailing 24h ALT returns"
        >
          <Lines
            data={h}
            time="open_time"
            unit="percent"
            series={[{ key: "dispersion", name: "Return dispersion" }]}
          />
        </Panel>
        <Panel
          title="Market dependence"
          subtitle="Weekly raw-return structure · no 4h recalculation"
          wide
        >
          <div className="inline-metrics">
            <span>
              MPC <b>{fmt(freshStructure ? s?.mpc : null, "decimal")}</b>
            </span>
            <span>
              MAPC <b>{fmt(freshStructure ? s?.mapc : null, "decimal")}</b>
            </span>
            <span>
              PC1{" "}
              <b>{fmt(freshStructure ? s?.pc1_variance : null, "percent")}</b>
            </span>
            <span>Measured {date(s?.as_of)}</span>
          </div>
          <Lines
            data={structures}
            time="as_of"
            step
            series={[
              { key: "mpc", name: "Mean correlation" },
              { key: "mapc", name: "Mean absolute correlation" },
              { key: "pc1_variance", name: "PC1 explained variance" },
            ]}
          />
        </Panel>
      </div>
    </>
  );
}

function SectorDetail({ id, at }: { id: string; at: string }) {
  const q = useQuery({
    queryKey: ["sector", id, at],
    queryFn: () => get<Result>(request(`sectors/${id}`, at)),
  });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const members = rows(q.data, "members"),
    history = rows(q.data, "history");
  return (
    <>
      <Warnings r={q.data} />
      <div className="detail-heading">
        <span className="badge">{id}</span>
        <h2>Sector anatomy</h2>
        <span>
          {members.length
            ? `${members.length} current constituents`
            : "Identity not active at this observation"}
        </span>
      </div>
      <div className="grid">
        <Panel
          title="Identity continuity"
          subtitle="Weekly size and observed age"
        >
          <Lines
            data={history}
            time="as_of"
            step
            series={[
              { key: "n_assets", name: "Members" },
              { key: "age_weeks", name: "Age (weeks)" },
            ]}
          />
        </Panel>
        <Panel
          title="Cohesion & continuity"
          subtitle="Weekly measured structure"
        >
          <Lines
            data={history}
            time="as_of"
            series={[
              {
                key: "residual_intra_corr",
                name: "Internal residual correlation",
              },
              { key: "separation_gap", name: "Separation gap" },
              { key: "jaccard", name: "Matched Jaccard" },
            ]}
          />
        </Panel>
        <Panel
          title="Constituents & factor exposures"
          subtitle="Select column headers to sort · frozen weekly fit"
          wide
        >
          <Table
            data={members}
            columns={[
              { key: "symbol", label: "Asset" },
              { key: "coherence_rank", label: "Coherence rank" },
              { key: "peer_corr", label: "Peer correlation", unit: "decimal" },
              { key: "beta_btc", label: "BTC β", unit: "decimal" },
              { key: "beta_alt", label: "ALT β", unit: "decimal" },
              { key: "r2", label: "R²", unit: "decimal" },
            ]}
          />
        </Panel>
        <Panel
          title="Membership audit"
          subtitle="Additions and removals known by selected observation"
          wide
        >
          <Table
            data={rows(q.data, "transitions")}
            columns={[
              { key: "as_of", label: "Snapshot" },
              { key: "transition", label: "Event" },
              { key: "n_added", label: "Added" },
              { key: "n_removed", label: "Removed" },
              { key: "added_assets", label: "New constituents" },
              { key: "removed_assets", label: "Departures" },
            ]}
          />
        </Panel>
      </div>
    </>
  );
}

function Explorer({ at, days }: { at: string; days: number }) {
  const [id, setId] = useState(""),
    [matrix, setMatrix] = useState(false),
    [kind, setKind] = useState("residual");
  const q = useQuery({
    queryKey: ["sectors", at, days],
    queryFn: () => get<Result>(request("sectors", at, `&days=${days}`)),
  });
  const cq = useQuery({
    queryKey: ["correlations", at, kind],
    queryFn: () => get<Result>(request("correlations", at, `&kind=${kind}`)),
    enabled: matrix,
  });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const sectors = rows(q.data, "sectors"),
    pairs = rows(q.data, "pairs"),
    summary = rows(q.data, "summary")[0],
    life = rows(q.data, "lifetimes"),
    history = rows(q.data, "history"),
    stability = rows(q.data, "stability");
  const labels = sectors.map((r) => String(r.persistent_id));
  const values = labels.map((a) =>
    labels.map((b) =>
      a === b
        ? num(sectors.find((r) => r.persistent_id === a)?.residual_intra_corr)
        : num(
            pairs.find(
              (r) =>
                (r.cluster_a === a && r.cluster_b === b) ||
                (r.cluster_a === b && r.cluster_b === a),
            )?.between_corr,
          ),
    ),
  );
  const flows = new Map<string, number>();
  rows(q.data, "migrations").forEach((r) => {
    const from = "Previous " + (r.previous_cluster || "Unassigned"),
      to = "Current " + (r.current_cluster || "Unassigned"),
      k = from + "|" + to;
    flows.set(k, (flows.get(k) || 0) + 1);
  });
  const links = [...flows].map(([k, value]) => ({
    source: k.split("|")[0],
    target: k.split("|")[1],
    value,
  }));
  const nodes = [...new Set(links.flatMap((l) => [l.source, l.target]))].map(
    (name) => ({ name }),
  );
  const lifetimeCounts = new Map<number, number>();
  life.forEach((r) => {
    const n = Number(r.observed_weeks);
    lifetimeCounts.set(n, (lifetimeCounts.get(n) || 0) + 1);
  });
  return (
    <>
      <Warnings r={q.data} />
      <div className="kpis">
        <KPI title="Active sectors" value={summary?.n_clusters} />
        <KPI
          title="Assignment rate"
          value={summary?.assignment_rate}
          unit="percent"
          detail="Assigned / clustering-input assets"
        />
        <KPI title="Clustered assets" value={summary?.n_clustered_assets} />
        <KPI
          title="Membership turnover"
          value={stability.at(-1)?.turnover}
          unit="percent"
          detail={`Latest measured transition: ${date(stability.at(-1)?.as_of)}`}
        />
      </div>
      <Panel
        title="Behavioral sectors"
        subtitle={`Weekly snapshot ${date(q.data.snapshot)} · select an identity to investigate`}
      >
        <Table
          data={sectors}
          onSelect={(r) => setId(String(r.persistent_id))}
          columns={[
            { key: "persistent_id", label: "Sector" },
            { key: "n_assets", label: "Members" },
            { key: "age_weeks", label: "Age · wk" },
            { key: "jaccard", label: "Jaccard", unit: "decimal" },
            { key: "raw_intra_corr", label: "Raw intra", unit: "decimal" },
            {
              key: "residual_intra_corr",
              label: "Residual intra",
              unit: "decimal",
            },
            {
              key: "residual_inter_corr",
              label: "Residual inter",
              unit: "decimal",
            },
            { key: "separation_gap", label: "Separation", unit: "decimal" },
            { key: "beta_btc", label: "BTC β", unit: "decimal" },
            { key: "beta_alt", label: "ALT β", unit: "decimal" },
            { key: "median_r2", label: "Median R²", unit: "decimal" },
            { key: "n_added", label: "Added" },
            { key: "n_removed", label: "Removed" },
            { key: "event", label: "Lifecycle" },
          ]}
        />
      </Panel>
      <div className="toolbar">
        <label>
          Explore observed identity{" "}
          <select value={id} onChange={(e) => setId(e.target.value)}>
            <option value="">Choose sector</option>
            {life.map((r) => (
              <option key={String(r.persistent_id)}>
                {String(r.persistent_id)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {id && <SectorDetail id={id} at={at} />}
      <div className="grid">
        <Panel
          title="Sector relationships"
          subtitle="Block-average pairwise residual correlation; diagonal excludes self-pairs"
        >
          <Heatmap x={labels} y={labels} values={values} />
          <p className="caption">
            These are asset-pair block averages, not correlations of sector
            portfolio returns.
          </p>
        </Panel>
        <Panel
          title="Cluster stability"
          subtitle="ARI and membership turnover · weekly"
        >
          <Lines
            data={stability}
            time="as_of"
            series={[
              { key: "ari", name: "Adjusted Rand index" },
              { key: "turnover", name: "Membership turnover" },
            ]}
          />
        </Panel>
        <Panel
          title="Historical sector sizes"
          subtitle="Observed weekly membership counts"
        >
          <Chart
            option={{
              xAxis: { type: "time" },
              yAxis: { type: "value" },
              series: labels.map((pid, i) => ({
                name: pid,
                type: "line",
                showSymbol: false,
                connectNulls: false,
                color: colors[i % colors.length],
                data: [...new Set(history.map((r) => String(r.as_of)))].map(
                  (t) => [
                    t,
                    num(
                      history.find(
                        (r) => r.as_of === t && r.persistent_id === pid,
                      )?.n_assets,
                    ),
                  ],
                ),
              })),
            }}
          />
        </Panel>
        <Panel
          title="Observed lifetime distribution"
          subtitle="As known at selection · active identities are right-censored"
        >
          <Chart
            option={{
              xAxis: {
                type: "category",
                name: "Weeks",
                data: [...lifetimeCounts.keys()].sort((a, b) => a - b),
              },
              yAxis: { type: "value", name: "Identities" },
              series: [
                {
                  type: "bar",
                  data: [...lifetimeCounts.keys()]
                    .sort((a, b) => a - b)
                    .map((k) => lifetimeCounts.get(k)),
                  barMaxWidth: 22,
                },
              ],
            }}
          />
        </Panel>
        <Panel
          title="Membership migration"
          subtitle="Previous → selected weekly snapshot · link width counts assets"
          wide
        >
          {nodes.length ? (
            <Chart
              height={360}
              option={{
                tooltip: { trigger: "item" },
                series: [
                  {
                    type: "sankey",
                    data: nodes,
                    links,
                    lineStyle: { color: "gradient", opacity: 0.35 },
                    label: { color: "#b8c5d6" },
                    nodeWidth: 8,
                    nodeGap: 12,
                    emphasis: { focus: "adjacency" },
                  },
                ],
              }}
            />
          ) : (
            <div className="empty">No previous snapshot available.</div>
          )}
        </Panel>
        <Panel
          title="Clustered asset correlation matrix"
          subtitle="Saved matrix ordered by persistent sector, then asset"
          wide
        >
          <div className="toolbar">
            <button onClick={() => setMatrix(!matrix)}>
              {matrix ? "Hide matrix" : "Load correlation matrix"}
            </button>
            <select
              aria-label="Correlation kind"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              <option value="residual">OLS residual · Ledoit–Wolf</option>
              <option value="raw">Raw returns · Pearson</option>
            </select>
          </div>
          {matrix &&
            (cq.isPending ? (
              <Loading />
            ) : cq.error ? (
              <ErrorState error={cq.error} />
            ) : (
              <Heatmap
                x={cq.data.data.labels as string[]}
                y={cq.data.data.labels as string[]}
                values={cq.data.data.values as (number | null)[][]}
              />
            ))}
        </Panel>
      </div>
    </>
  );
}

function Performance({
  at,
  horizon,
  days,
}: {
  at: string;
  horizon: string;
  days: number;
}) {
  const [metric, setMetric] = useState("rs_alt"),
    [method, setMethod] = useState("basket"),
    [selected, setSelected] = useState<string[]>([]);
  const q = useQuery({
    queryKey: ["performance", at, horizon, metric, method, selected, days],
    queryFn: () =>
      get<Result>(
        request(
          "performance",
          at,
          `&horizon=${horizon}&metric=${metric}&methodology=${method}&ids=${selected.join(",")}&days=${days}`,
        ),
      ),
  });
  const labels: Record<string, string> = {
    sector: "Absolute return",
    rs_alt: "ALT-relative strength",
    rs_btc: "BTC-relative strength",
    residual: "Residual diagnostic",
    excess_alt: "ALT excess return",
    excess_btc: "BTC excess return",
  };
  const all = rows(q.data, "leaderboard"),
    history = rows(q.data, "history"),
    ids = (q.data?.data.selected as string[]) || [],
    col = `${metric}_${horizon}`;
  const present = [...new Set(history.map((r) => String(r.timestamp)))].sort();
  const times = present.length
    ? Array.from(
        {
          length:
            Math.round(
              (Date.parse(present.at(-1)!) - Date.parse(present[0])) / 14400000,
            ) + 1,
        },
        (_, i) => new Date(Date.parse(present[0]) + i * 14400000).toISOString(),
      )
    : [];
  const lines = (field: string) =>
    ids.map((id) => ({
      name: id,
      type: "line",
      showSymbol: false,
      connectNulls: false,
      lineStyle: { width: 1.6 },
      data: times.map((t) => [
        t,
        num(
          history.find((r) => r.timestamp === t && r.persistent_id === id)?.[
            field
          ],
        ),
      ]),
    }));
  const ranking = lines("selected_rank");
  const indexKey =
    metric === "sector"
      ? "sector_index"
      : metric === "residual"
        ? "residual_index"
        : metric === "rs_btc" || metric === "excess_btc"
          ? "rs_btc_index"
          : "rs_alt_index";
  // Select one contiguous common segment ending at the last jointly valid observation.
  const common = times.filter((t) =>
    ids.every(
      (id) =>
        num(
          history.find((r) => r.timestamp === t && r.persistent_id === id)?.[
            indexKey
          ],
        ) !== null,
    ),
  );
  let commonStart = common.length - 1;
  while (
    commonStart > 0 &&
    Date.parse(common[commonStart]) - Date.parse(common[commonStart - 1]) ===
      14400000
  )
    commonStart--;
  const segment = common.slice(Math.max(commonStart, 0));
  const indices = ids.map((id) => {
    const first = num(
      history.find(
        (r) => r.timestamp === segment[0] && r.persistent_id === id,
      )?.[indexKey],
    );
    return {
      name: id,
      type: "line",
      showSymbol: false,
      connectNulls: false,
      data: segment.map((t) => [
        t,
        first
          ? (100 *
              Number(
                history.find(
                  (r) => r.timestamp === t && r.persistent_id === id,
                )?.[indexKey],
              )) /
            first
          : null,
      ]),
    };
  });
  return (
    <>
      <div className="toolbar">
        <div className="segmented">
          <button
            className={method === "basket" ? "active" : ""}
            onClick={() => setMethod("basket")}
          >
            Current-basket retrospective
          </button>
          <button
            className={method === "dynamic" ? "active" : ""}
            onClick={() => setMethod("dynamic")}
          >
            Dynamic historical
          </button>
        </div>
        <select
          aria-label="Performance measure"
          value={metric}
          onChange={(e) => setMetric(e.target.value)}
        >
          {Object.entries(labels).map(([v, n]) => (
            <option key={v} value={v}>
              {n}
            </option>
          ))}
        </select>
      </div>
      <Notice
        text={
          method === "basket"
            ? "Retrospective basket: trailing returns of the constituents known at the selected observation. A young identity can have a longer basket history."
            : "Dynamic history: memberships effective during each return interval. At a Monday boundary, the closing return belongs to the previous snapshot."
        }
      />
      <Warnings r={q.data} />
      <ErrorState error={q.error} />
      {q.isPending ? (
        <Loading />
      ) : (
        <>
          <div className="kpis">
            <KPI
              title="Sectors with valid metrics"
              value={q.data?.data.ranked_count}
            />
            <KPI
              title="Leadership breadth"
              value={q.data?.data.leadership_breadth}
              unit="percent"
              detail={`Share with positive ${labels[metric].toLowerCase()}`}
            />
            <KPI
              title={`Leading · ${all.find((r) => num(r[col]) !== null)?.persistent_id || "N/A"}`}
              value={all.find((r) => num(r[col]) !== null)?.[col]}
              unit={metric.startsWith("excess") ? "pp" : "percent"}
            />
            <KPI
              title="Comparison horizon"
              value={Number(horizon.replace("d", ""))}
              detail="Calendar days · six observations per day"
            />
          </div>
          <Panel
            title="Sector leadership"
            subtitle={`${labels[metric]} · ${horizon.toUpperCase()} · ranks exclude unavailable values`}
          >
            <Table
              data={all}
              columns={[
                { key: "persistent_id", label: "Sector" },
                { key: "selected_rank", label: "Rank" },
                { key: "as_of", label: "Membership snapshot" },
                { key: "n_assets", label: "Members" },
                {
                  key: col,
                  label: labels[metric],
                  unit: metric.startsWith("excess") ? "pp" : "percent",
                },
                {
                  key: `sector_${horizon}`,
                  label: "Absolute",
                  unit: "percent",
                },
                { key: `rs_alt_${horizon}`, label: "ALT RS", unit: "percent" },
                { key: `rs_btc_${horizon}`, label: "BTC RS", unit: "percent" },
                {
                  key: `residual_${horizon}`,
                  label: "Residual",
                  unit: "percent",
                },
                {
                  key: "return_coverage",
                  label: "Return coverage",
                  unit: "percent",
                },
              ]}
            />
          </Panel>
          <div className="grid">
            <Panel title="Multi-horizon performance" subtitle={labels[metric]}>
              <Heatmap
                x={horizons.map((h) => h.toUpperCase())}
                y={all.map((r) => String(r.persistent_id))}
                values={all.map((r) =>
                  horizons.map((h) => num(r[`${metric}_${h}`])),
                )}
                percent
              />
            </Panel>
            <Panel
              title="Leadership spread"
              subtitle={`${horizon.toUpperCase()} · all valid sectors ranked`}
            >
              <Chart
                option={{
                  grid: { left: 65, right: 30, top: 25, bottom: 40 },
                  xAxis: {
                    type: "value",
                    axisLabel: {
                      formatter: (v: number) => (v * 100).toFixed(0) + "%",
                    },
                  },
                  yAxis: {
                    type: "category",
                    inverse: true,
                    data: all
                      .filter((r) => num(r[col]) !== null)
                      .map((r) => r.persistent_id),
                  },
                  series: [
                    {
                      type: "bar",
                      barMaxWidth: 18,
                      data: all
                        .filter((r) => num(r[col]) !== null)
                        .map((r) => ({
                          value: r[col],
                          itemStyle: {
                            color: Number(r[col]) < 0 ? "#ec7185" : "#43dfb7",
                          },
                        })),
                    },
                  ],
                }}
              />
            </Panel>
          </div>
          <Panel
            title="Compare sector histories"
            subtitle="Select up to 12 identities"
          >
            <div className="sector-chips">
              {[
                ...new Set([
                  ...all.map((r) => String(r.persistent_id)),
                  ...ids,
                ]),
              ].map((id) => (
                <button
                  key={id}
                  className={ids.includes(id) ? "active" : ""}
                  onClick={() => {
                    const next = ids.includes(id)
                      ? ids.filter((i) => i !== id)
                      : [...ids, id];
                    setSelected(next.slice(0, 12));
                  }}
                >
                  {id}
                </button>
              ))}
            </div>
            <Chart
              option={{
                xAxis: { type: "time" },
                yAxis: {
                  type: "value",
                  axisLabel: {
                    formatter: (v: number) => (v * 100).toFixed(1) + "%",
                  },
                },
                dataZoom: [{ type: "inside" }],
                series: lines(col),
              }}
            />
          </Panel>
          <div className="grid">
            <Panel
              title="Leadership rank evolution"
              subtitle="Ranks recomputed among contemporaneous valid peers"
            >
              <Chart
                option={{
                  xAxis: { type: "time" },
                  yAxis: {
                    type: "value",
                    inverse: true,
                    min: 1,
                    minInterval: 1,
                  },
                  series: ranking,
                }}
              />
            </Panel>
            <Panel
              title="Sector & benchmark returns"
              subtitle={`First selected identity · ${horizon.toUpperCase()} trailing returns`}
            >
              <Lines
                data={history.filter((r) => r.persistent_id === ids[0])}
                unit="percent"
                series={[
                  { key: `sector_${horizon}`, name: ids[0] || "Sector" },
                  { key: `alt_${horizon}`, name: "ALT benchmark" },
                  { key: `btc_${horizon}`, name: "BTC benchmark" },
                ]}
              />
              <p className="caption">
                Raw trailing returns for the selected sector and both
                benchmarks.
              </p>
            </Panel>
            <Panel
              title="Sector leadership breadth"
              subtitle="Share of valid contemporaneous sectors with positive selected measure"
            >
              <Lines
                data={rows(q.data, "breadth_history")}
                unit="percent"
                series={[{ key: "breadth", name: "Positive sector share" }]}
              />
            </Panel>
            {method === "dynamic" && (
              <Panel
                title="Common-interval indices"
                subtitle={`${indexKey} · rebased to 100 · ${date(segment[0])} to ${date(segment.at(-1))}`}
                wide
              >
                {segment.length ? (
                  <Chart
                    option={{
                      xAxis: { type: "time" },
                      yAxis: { type: "value", scale: true },
                      series: indices,
                    }}
                  />
                ) : (
                  <div className="empty">
                    These identities have no common contiguous index interval.
                  </div>
                )}
              </Panel>
            )}
          </div>
        </>
      )}
    </>
  );
}

export default function App() {
  const client = useQueryClient();
  const meta = useQuery({
    queryKey: ["metadata"],
    queryFn: () => get<Metadata>("metadata"),
  });
  const [page, setPage] = useState("market"),
    [historical, setHistorical] = useState(""),
    [horizon, setHorizon] = useState("7d"),
    [days, setDays] = useState(90),
    [methodology, setMethodology] = useState(false);
  const at = historical || meta.data?.latest || "";
  const observations = meta.data?.observations || [];
  const snapshot = meta.data?.snapshots.filter((s) => s <= at).at(-1);
  const active =
    snapshot && Date.parse(at) < Date.parse(snapshot) + 604800000
      ? snapshot
      : null;
  const stale = meta.data?.latest
    ? Date.now() - Date.parse(meta.data.latest) > 8 * 3600000
    : true;
  const nav = [
    {
      id: "market",
      name: "Market Overview",
      icon: Activity,
      desc: "The market, in context",
    },
    {
      id: "sectors",
      name: "Sector Explorer",
      icon: Network,
      desc: "Structure beneath the surface",
    },
    {
      id: "performance",
      name: "Relative Performance",
      icon: ChartNoAxesCombined,
      desc: "Where leadership emerges",
    },
  ];
  return (
    <div className="app">
      <aside>
        <a className="brand" href="#" onClick={(e) => e.preventDefault()}>
          <span className="brand-icon">V</span>
          <span>
            VECTOR<small>MARKET INTELLIGENCE</small>
          </span>
        </a>
        <div className="nav-caption">RESEARCH WORKSPACE</div>
        <nav>
          {nav.map((n) => (
            <button
              key={n.id}
              className={page === n.id ? "active" : ""}
              onClick={() => setPage(n.id)}
            >
              <n.icon size={18} />
              {n.name}
              {page === n.id && <ChevronRight size={14} />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div>
            <Database size={16} /> BINANCE SPOT / USDT
          </div>
          <p>
            Behavioral sectors.
            <br />
            Measured relationships.
          </p>
          <span>LOCAL ANALYTICS · V1.0</span>
        </div>
      </aside>
      <div className="main">
        <header>
          <div className="breadcrumb">
            <PanelLeftClose size={16} />
            <span>Workspace</span>
            <ChevronRight size={14} />
            <b>{nav.find((n) => n.id === page)?.name}</b>
          </div>
          <div className="header-actions">
            <span className={"status " + (stale ? "stale" : "")}>
              {stale ? "STALE EXPORTS" : "DATA CURRENT"}
            </span>
            <button
              aria-label="Refresh analytical outputs"
              title="Reload saved outputs; does not run research notebooks"
              onClick={() => client.invalidateQueries()}
            >
              <RefreshCw size={16} />
            </button>
            <button
              aria-label="Open methodology"
              onClick={() => setMethodology(true)}
            >
              <Info size={17} />
            </button>
          </div>
        </header>
        <main>
          <div className="page-heading">
            <div className="eyebrow">BEHAVIORAL CRYPTO RESEARCH</div>
            <h1>{nav.find((n) => n.id === page)?.name}</h1>
            <p>
              {nav.find((n) => n.id === page)?.desc}. Statistical evidence from
              your local research outputs.
            </p>
          </div>
          <div className="context-bar">
            <label>
              Observation date · UTC
              <input
                aria-label="Observation date"
                type="date"
                value={at.slice(0, 10)}
                min={observations[0]?.slice(0, 10)}
                max={observations.at(-1)?.slice(0, 10)}
                onChange={(e) => {
                  const found = observations.find((t) =>
                    t.startsWith(e.target.value),
                  );
                  if (found) setHistorical(found);
                }}
              />
            </label>
            <label>
              Available 4h close
              <select
                aria-label="Observation time"
                value={at}
                onChange={(e) => setHistorical(e.target.value)}
              >
                {observations
                  .filter((t) => t.startsWith(at.slice(0, 10)))
                  .map((t) => (
                    <option value={t} key={t}>
                      {t.slice(11, 16)} UTC
                    </option>
                  ))}
              </select>
            </label>
            <div>
              <span>Weekly snapshot</span>
              <b>{active ? date(active) : "Expired / unavailable"}</b>
            </div>
            <div>
              <span>Latest analytical observation</span>
              <b>
                {meta.data?.latest?.replace("T", " ").slice(0, 16) || "N/A"} UTC
              </b>
            </div>
            <button
              className={!historical ? "active" : ""}
              onClick={() => setHistorical("")}
            >
              {historical
                ? "Historical mode · return to latest"
                : "Latest available mode"}
            </button>
          </div>
          <div className="view-controls">
            <div className="segmented" aria-label="Return horizon">
              {horizons.map((h) => (
                <button
                  className={horizon === h ? "active" : ""}
                  key={h}
                  onClick={() => setHorizon(h)}
                >
                  {h.toUpperCase()}
                </button>
              ))}
            </div>
            <label>
              Chart window{" "}
              <select
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
              >
                <option value={30}>30 days</option>
                <option value={90}>90 days</option>
                <option value={366}>All research history</option>
              </select>
            </label>
            <span>UTC · Weekly structure / 4h performance</span>
          </div>
          {stale && meta.data && (
            <Notice
              text={`Viewing saved research, not a live feed. Latest analytical data: ${meta.data.latest}. Raw-data updates do not refresh these notebook exports.`}
            />
          )}
          <ErrorState error={meta.error} />
          {meta.isPending ? (
            <Loading />
          ) : (
            at &&
            (page === "market" ? (
              <Market at={at} horizon={horizon} days={days} />
            ) : page === "sectors" ? (
              <Explorer at={at} days={days} />
            ) : (
              <Performance at={at} horizon={horizon} days={days} />
            ))
          )}
          <footer>
            VECTOR / Research terminal
            <span>
              Local Parquet · UTC availability time · No forward-filled returns
            </span>
          </footer>
        </main>
      </div>
      {methodology && (
        <div className="modal-backdrop" onClick={() => setMethodology(false)}>
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Methodology"
            className="modal"
            onClick={(e) => e.stopPropagation()}
          >
            <button className="close" onClick={() => setMethodology(false)}>
              Close
            </button>
            <div className="eyebrow">RESEARCH CONTRACT</div>
            <h2>Methodology & provenance</h2>
            <p>
              Behavioral groups are discovered from statistical relationships,
              with no narrative labels. Saved OLS residual matrices use BTC and
              asset-specific leave-one-out ALT factors; the separate BTC/ETH
              experiment is excluded.
            </p>
            <pre>{JSON.stringify(meta.data?.config, null, 2)}</pre>
            <p>
              Market breadth is the fraction of eligible ALT assets with
              positive trailing 24h returns. MPC is mean pairwise raw
              correlation; MAPC is mean absolute pairwise correlation; PC1 is
              the first component’s explained variance.
            </p>
            <p>
              Excess return = sector return − benchmark return (percentage
              points). Relative strength = (1 + sector return) / (1 + benchmark
              return) − 1. Relative strength index = 100 × sector index /
              benchmark index. This is not the RSI oscillator.
            </p>
            <p>
              Dynamic returns belong to (snapshot, snapshot + 7 days].
              Current-basket observations belong to [snapshot, snapshot + 7
              days). Saved timestamps already reflect availability; no further
              shift is applied. Missing values remain N/A.
            </p>
            <p>
              Residual performance is a factor-adjusted research diagnostic.
              Retrospective fitted residuals are not out-of-sample alpha.
              Observed lifetimes are truncated at the selection, with active
              identities right-censored.
            </p>
            {meta.data?.warnings.map((w) => (
              <Notice key={w} text={w} />
            ))}
            <details>
              <summary>Dataset inventory</summary>
              {meta.data?.datasets.map((d) => (
                <p key={d.name}>
                  {d.available ? "✓" : "Unavailable"} {d.name} ·{" "}
                  {d.rows?.toLocaleString() || "N/A"} rows
                </p>
              ))}
            </details>
          </section>
        </div>
      )}
    </div>
  );
}
