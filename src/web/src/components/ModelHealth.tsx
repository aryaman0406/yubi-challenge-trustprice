import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ModelHealthResponse } from "../types";

const PERIOD_GROUPS = ["before_stress", "during_stress", "after_stress", "overall"];
const BUCKET_GROUPS = ["liquid", "semi_liquid", "illiquid", "never_traded", "cold_start"];
const SMALL_SAMPLE_THRESHOLD = 60;

export default function ModelHealth({ health }: { health: ModelHealthResponse | null }) {
  const [source, setSource] = useState<"obs" | "truth">("obs");
  const [level, setLevel] = useState<number>(0.9);

  if (!health) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--text-muted)" }}>Loading model health metrics...</p>
      </div>
    );
  }

  const rows = source === "obs" ? health.obs_metrics : health.truth_metrics;
  const filteredByLevel = rows.filter((r) => Math.abs(r.level - level) < 1e-6);

  const periodChartData = PERIOD_GROUPS.map((grp) => {
    const entry: Record<string, string | number> = {
      group: grp,
      target: Math.round(level * 100),
    };
    for (const m of ["quantile", "conformal_static", "conformal_aci"]) {
      const hit = filteredByLevel.find((r) => r.group === grp && r.method === m);
      if (hit) {
        entry[m] = Number((hit.coverage * 100).toFixed(2));
      }
    }
    return entry;
  });

  const bucketRows = filteredByLevel.filter((r) => BUCKET_GROUPS.includes(r.group) && r.method === "conformal_aci");
  const bucketChartData = bucketRows.map((r) => ({
    group: r.group,
    actual_pct: Number((r.coverage * 100).toFixed(2)),
    target_pct: Math.round(r.level * 100),
    width_bps: r.mean_width_bps ?? 0,
    n: r.n,
  }));

  return (
    <div>
      <div className="banner banner-warn">
        <strong>Under-Coverage &amp; Stress Notice:</strong> Static split conformal fails during the stress regime
        (exchangeability breaks). On observed trades across the 4 benchmark seeds, even adaptive conformal (ACI)
        under-covers the nominal target and produces wider intervals. Refusal lowers error on accepted cases without
        guaranteeing coverage.
      </div>

      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <h2 style={{ margin: 0 }}>Model Health &amp; Calibration (Seed {health.seed})</h2>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <label className="field">
              Evaluation Target
              <select value={source} onChange={(e) => setSource(e.target.value as "obs" | "truth")}>
                <option value="obs">Observed Test Trades</option>
                <option value="truth">Hidden Evaluation Truth</option>
              </select>
            </label>
            <label className="field">
              Nominal Target
              <select value={level} onChange={(e) => setLevel(Number(e.target.value))}>
                <option value={0.8}>80%</option>
                <option value={0.9}>90%</option>
                <option value={0.95}>95%</option>
              </select>
            </label>
          </div>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <h3>Coverage vs. {Math.round(level * 100)}% Target by Period</h3>
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <BarChart data={periodChartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="group" tick={{ fill: "var(--text-muted)", fontSize: 12 }} stroke="var(--border)" />
                <YAxis domain={[0, 100]} unit="%" tick={{ fill: "var(--text-muted)", fontSize: 12 }} stroke="var(--border)" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--border)",
                    color: "var(--text)",
                    borderRadius: 6,
                  }}
                  cursor={{ fill: "var(--surface-alt)", opacity: 0.5 }}
                />
                <Legend wrapperStyle={{ color: "var(--text)" }} />
                <ReferenceLine y={level * 100} stroke="#dc2626" strokeDasharray="4 4" />
                <Bar dataKey="quantile" name="Quantile" fill="#94a3b8" />
                <Bar dataKey="conformal_static" name="Static Conformal" fill="#f59e0b" />
                <Bar dataKey="conformal_aci" name="ACI Conformal" fill="#2563eb" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="card">
          <h3>Refusal Curve: Accepted MAE &amp; Coverage vs. Refusal Rate</h3>
          <div style={{ width: "100%", height: 260 }}>
            <ResponsiveContainer>
              <LineChart data={health.refusal_curve}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis
                  dataKey="refusal_rate"
                  tickFormatter={(v) => `${Math.round(Number(v) * 100)}%`}
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                  stroke="var(--border)"
                />
                <YAxis yAxisId="left" tick={{ fill: "var(--text-muted)", fontSize: 12 }} stroke="var(--border)" />
                <YAxis yAxisId="right" orientation="right" domain={[0, 1]} tick={{ fill: "var(--text-muted)", fontSize: 12 }} stroke="var(--border)" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--border)",
                    color: "var(--text)",
                    borderRadius: 6,
                  }}
                  cursor={{ stroke: "var(--text-muted)", strokeDasharray: "3 3" }}
                />
                <Legend wrapperStyle={{ color: "var(--text)" }} />
                <Line yAxisId="left" type="monotone" dataKey="accepted_mae" name="Accepted MAE (bps)" stroke="#2563eb" strokeWidth={2} />
                <Line yAxisId="right" type="monotone" dataKey="accepted_cov90" name="Accepted Cov90" stroke="#16a34a" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <section className="card">
        <h3>ACI Coverage &amp; Width by Liquidity / Holdout Bucket ({Math.round(level * 100)}% Target)</h3>
        {bucketChartData.length === 0 ? (
          <p style={{ margin: 0, color: "var(--text-muted)" }}>No bucket rows for this selection.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bucket</th>
                  <th className="num">n</th>
                  <th className="num">Target</th>
                  <th className="num">Actual</th>
                  <th className="num">Mean Width (bps)</th>
                  <th>Flags</th>
                </tr>
              </thead>
              <tbody>
                {bucketChartData.map((b) => {
                  const below = b.actual_pct < b.target_pct;
                  const small = b.n < SMALL_SAMPLE_THRESHOLD;
                  return (
                    <tr key={b.group}>
                      <td>{b.group}</td>
                      <td className="num">{b.n}</td>
                      <td className="num">{b.target_pct.toFixed(1)}%</td>
                      <td className="num">{b.actual_pct.toFixed(2)}%</td>
                      <td className="num">{b.width_bps.toFixed(2)}</td>
                      <td>
                        {below ? <span className="badge badge-review">BELOW TARGET</span> : <span className="badge badge-quote">AT/ABOVE TARGET</span>}{" "}
                        {small && <span className="badge badge-caution">SMALL SAMPLE (n&lt;{SMALL_SAMPLE_THRESHOLD})</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <h3>Refusal Performance by Period (Always Showing Refusal Rate Alongside Accepted MAE)</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Period</th>
                <th className="num">n</th>
                <th className="num">Refused</th>
                <th className="num">Refusal Rate</th>
                <th className="num">All MAE</th>
                <th className="num">Accepted MAE</th>
                <th className="num">Refused MAE</th>
                <th className="num">Error Reduction vs. Random</th>
                <th className="num">Accepted Cov90</th>
              </tr>
            </thead>
            <tbody>
              {health.refusal_period_summary.map((r) => (
                <tr key={r.period}>
                  <td>{r.period}</td>
                  <td className="num">{r.n}</td>
                  <td className="num">{r.refused_n}</td>
                  <td className="num">{(r.refusal_rate * 100).toFixed(1)}%</td>
                  <td className="num">{r.all_mae.toFixed(2)}</td>
                  <td className="num">{r.accepted_mae !== null ? r.accepted_mae.toFixed(2) : "—"}</td>
                  <td className="num">{r.refused_mae !== null ? r.refused_mae.toFixed(2) : "—"}</td>
                  <td className="num">
                    {r.error_reduction_vs_random !== null ? `${r.error_reduction_vs_random >= 0 ? "+" : ""}${r.error_reduction_vs_random.toFixed(2)}` : "—"}
                  </td>
                  <td className="num">{r.accepted_cov90 !== null ? `${(r.accepted_cov90 * 100).toFixed(1)}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h3>Provenance Hashes &amp; Calibration Sources</h3>
        <div style={{ fontSize: "0.84rem", marginBottom: 8 }}>
          <strong>ACI State Date:</strong> {health.aci_state_as_of_date} |{" "}
          <strong>Staleness Coef:</strong> {health.staleness_coef.toFixed(4)} |{" "}
          <strong>Data Hash:</strong> <code>{health.hashes.data_hash}</code> |{" "}
          <strong>Model Hash:</strong> <code>{health.hashes.model_hash}</code> |{" "}
          <strong>Code Hash:</strong> <code>{health.hashes.code_version_hash}</code>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Tier</th>
                <th>80% Source</th>
                <th>90% Source</th>
                <th>95% Source</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(health.calibration_sources).map(([tier, lvls]) => (
                <tr key={tier}>
                  <td>{tier}</td>
                  <td>{lvls["0.8"] ?? lvls["0.80"] ?? "—"}</td>
                  <td>{lvls["0.9"] ?? lvls["0.90"] ?? "—"}</td>
                  <td>{lvls["0.95"] ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
