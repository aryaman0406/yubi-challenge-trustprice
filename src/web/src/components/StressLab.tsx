import { useEffect, useRef, useState } from "react";
import { runStress } from "../api";
import type { BondListItem, StressResponse } from "../types";
import { DecisionBadge } from "./ValuationDesk";

const RATINGS = ["AAA", "AA", "A", "BBB", "BB", "B"];

export default function StressLab({
  bonds,
  defaultAsOfDate,
}: {
  bonds: BondListItem[];
  defaultAsOfDate: string;
}) {
  const [bondId, setBondId] = useState(bonds[0]?.bond_id ?? "");
  const [shockBps, setShockBps] = useState(150);
  const [downgradeSteps, setDowngradeSteps] = useState(1);
  const [overrideStaleness, setOverrideStaleness] = useState(false);
  const [stalenessDays, setStalenessDays] = useState(60);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StressResponse | null>(null);
  const reqIdRef = useRef(0);

  function invalidateResult() {
    reqIdRef.current += 1;
    setResult(null);
    setError(null);
    setLoading(false);
  }

  useEffect(() => {
    if (!bondId && bonds.length > 0) {
      setBondId(bonds[0].bond_id);
    }
  }, [bonds, bondId]);

  const selectedBond = bonds.find((b) => b.bond_id === bondId);
  const currentIdx = selectedBond ? RATINGS.indexOf(selectedBond.rating) : -1;
  const targetRating =
    currentIdx >= 0 ? RATINGS[Math.min(currentIdx + downgradeSteps, RATINGS.length - 1)] : "—";
  const clampedAtB = currentIdx >= 0 && currentIdx + downgradeSteps >= RATINGS.length - 1;

  async function handleRun(e: React.FormEvent) {
    e.preventDefault();
    if (!bondId) return;
    const reqId = ++reqIdRef.current;
    setResult(null);
    setLoading(true);
    setError(null);
    try {
      const res = await runStress({
        bond_id: bondId,
        spread_shock_bps: shockBps,
        rating_downgrade_steps: downgradeSteps,
        ...(overrideStaleness ? { staleness_days_override: stalenessDays } : {}),
        as_of_date: defaultAsOfDate || undefined,
        method: "conformal_aci",
        interval_level: 0.9,
      });
      if (reqId !== reqIdRef.current) return;
      setResult(res);
    } catch (err: unknown) {
      if (reqId !== reqIdRef.current) return;
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (reqId === reqIdRef.current) {
        setLoading(false);
      }
    }
  }

  function getSelectedWidth(p: StressResponse["before"]): string {
    const iv = p.intervals.find((x) => Math.abs(x.level - p.interval_level) < 1e-6);
    if (!iv || iv.spread_lower_bps === null || iv.spread_upper_bps === null) {
      return "Unavailable";
    }
    return `${(iv.spread_upper_bps - iv.spread_lower_bps).toFixed(2)} bps`;
  }

  return (
    <div>
      <section className="card">
        <h2>Stress Scenario Controls (Non-Mutating)</h2>
        <form onSubmit={handleRun}>
          <div className="form-grid">
            <label className="field">
              Bond
              <select value={bondId} onChange={(e) => { invalidateResult(); setBondId(e.target.value); }} disabled={bonds.length === 0}>
                {bonds.map((b) => (
                  <option key={b.bond_id} value={b.bond_id}>
                    {b.bond_id} ({b.rating}, {b.sector})
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              Spread Shock: {shockBps >= 0 ? `+${shockBps}` : shockBps} bps
              <input
                type="range"
                min={-200}
                max={500}
                step={25}
                value={shockBps}
                onChange={(e) => { invalidateResult(); setShockBps(Number(e.target.value)); }}
              />
            </label>

            <label className="field">
              Downgrade Notches: +{downgradeSteps} ({selectedBond?.rating ?? "—"} → {targetRating}
              {clampedAtB ? ", clamped at B" : ""})
              <input
                type="range"
                min={0}
                max={5}
                step={1}
                value={downgradeSteps}
                onChange={(e) => { invalidateResult(); setDowngradeSteps(Number(e.target.value)); }}
              />
            </label>

            <label className="field">
              <span style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span>
                  Staleness: {overrideStaleness ? `Explicit override: ${stalenessDays} days` : "actual trade history"}
                </span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontWeight: 600, color: "var(--text)", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={overrideStaleness}
                    onChange={(e) => { invalidateResult(); setOverrideStaleness(e.target.checked); }}
                  />
                  Override staleness
                </span>
              </span>
              <input
                type="range"
                min={0}
                max={365}
                step={5}
                value={stalenessDays}
                disabled={!overrideStaleness}
                aria-label="Staleness Override Days"
                onChange={(e) => { invalidateResult(); setStalenessDays(Number(e.target.value)); }}
              />
            </label>
          </div>

          <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginTop: 0 }}>
            Rating scale is bounded at <strong>B</strong> (lowest rating in universe; further notches clamp at B).
          </p>

          <button type="submit" className="btn btn-primary" disabled={loading || !bondId}>
            {loading ? "Running Stress..." : "Run Stress Scenario"}
          </button>
        </form>
      </section>

      {error && (
        <div className="banner banner-bad" role="alert">
          <strong>Stress Error:</strong> {error}
        </div>
      )}

      {!result && !loading && !error && (
        <div className="card">
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            Adjust shock, downgrade, and staleness sliders, then click <strong>Run Stress Scenario</strong>.
          </p>
        </div>
      )}

      {result && (
        <>
          <div className="grid-2">
            {(
              [
                ["Before Stress", result.before],
                ["After Stress", result.after],
              ] as const
            ).map(([title, p]) => (
              <section key={title} className="card">
                <h3>{title}</h3>
                {p.decision === "MANUAL_REVIEW" && (
                  <div className="indicative-hero">
                    INDICATIVE ONLY — MANUAL REVIEW REQUIRED
                  </div>
                )}
                <div style={{ marginBottom: 8 }}>
                  <DecisionBadge decision={p.decision} />
                </div>
                <div className="table-wrap">
                  <table>
                    <tbody>
                      <tr>
                        <td>Rating</td>
                        <td className="num">{String(p.inputs.rating)}</td>
                      </tr>
                      <tr>
                        <td>Clean Price ({p.price_status})</td>
                        <td className="num">{p.point_clean_price.toFixed(4)}</td>
                      </tr>
                      <tr>
                        <td>Point Spread</td>
                        <td className="num">{p.point_spread_bps.toFixed(2)} bps</td>
                      </tr>
                      <tr>
                        <td>90% Interval Width</td>
                        <td className="num">{getSelectedWidth(p)}</td>
                      </tr>
                      <tr>
                        <td>Reason Codes</td>
                        <td>{p.reason_codes.join(", ")}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </section>
            ))}
          </div>

          <section className="card">
            <h3>Explicit Stress Assumptions (from API)</h3>
            <ul style={{ margin: 0, paddingLeft: 20 }}>
              {result.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
