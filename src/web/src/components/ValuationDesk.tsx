import { useEffect, useRef, useState } from "react";
import { valuateBond } from "../api";
import type { BondListItem, ValuationPassport } from "../types";

interface Props {
  bonds: BondListItem[];
  defaultAsOfDate: string;
  passport: ValuationPassport | null;
  onPassportChange: (p: ValuationPassport | null) => void;
}

export function DecisionBadge({ decision }: { decision: ValuationPassport["decision"] }) {
  const cls =
    decision === "QUOTE"
      ? "badge badge-quote"
      : decision === "QUOTE_WITH_CAUTION"
      ? "badge badge-caution"
      : "badge badge-review";
  const label =
    decision === "QUOTE"
      ? "[PASS] QUOTE"
      : decision === "QUOTE_WITH_CAUTION"
      ? "[WARN] QUOTE WITH CAUTION"
      : "[STOP] MANUAL REVIEW";
  return <span className={cls}>{label}</span>;
}

export default function ValuationDesk({ bonds, defaultAsOfDate, passport, onPassportChange }: Props) {
  const [mode, setMode] = useState<"picker" | "custom">("picker");
  const [selectedBondId, setSelectedBondId] = useState<string>(bonds[0]?.bond_id ?? "");
  const [asOfDate, setAsOfDate] = useState<string>(defaultAsOfDate);
  const [method, setMethod] = useState<"conformal_aci" | "conformal_static">("conformal_aci");
  const [intervalLevel, setIntervalLevel] = useState<number>(0.9);

  // Custom bond fields
  const [customId, setCustomId] = useState("CUSTOM-001");
  const [bondType, setBondType] = useState("fixed");
  const [issueDate, setIssueDate] = useState("2024-01-15");
  const [maturityDate, setMaturityDate] = useState("2029-01-15");
  const [couponRate, setCouponRate] = useState("0.055");
  const [frequency, setFrequency] = useState("2");
  const [dayCount, setDayCount] = useState("ACT/365F");
  const [sector, setSector] = useState("Financials");
  const [issuerId, setIssuerId] = useState("CUSTOM-ISS");
  const [rating, setRating] = useState("BBB");
  const [tier, setTier] = useState("semi_liquid");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reqIdRef = useRef(0);

  function invalidateResult() {
    reqIdRef.current += 1;
    onPassportChange(null);
    setError(null);
    setLoading(false);
  }

  useEffect(() => {
    if (!selectedBondId && bonds.length > 0) {
      setSelectedBondId(bonds[0].bond_id);
    }
  }, [bonds, selectedBondId]);

  useEffect(() => {
    if (!asOfDate && defaultAsOfDate) {
      setAsOfDate(defaultAsOfDate);
    }
  }, [defaultAsOfDate, asOfDate]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const reqId = ++reqIdRef.current;
    onPassportChange(null);
    setLoading(true);
    setError(null);
    try {
      const payload =
        mode === "picker"
          ? {
              bond_id: selectedBondId,
              as_of_date: asOfDate || undefined,
              method,
              interval_level: intervalLevel,
            }
          : {
              bond_id: customId,
              bond_type: bondType,
              issue_date: issueDate,
              maturity_date: maturityDate,
              coupon_rate: Number(couponRate),
              frequency: Number(frequency),
              day_count: dayCount,
              face_value: 100.0,
              sector,
              issuer_id: issuerId,
              rating,
              liquidity_tier: tier,
              as_of_date: asOfDate || undefined,
              method,
              interval_level: intervalLevel,
            };
      const result = await valuateBond(payload);
      if (reqId !== reqIdRef.current) return;
      onPassportChange(result);
    } catch (err: unknown) {
      if (reqId !== reqIdRef.current) return;
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      if (reqId === reqIdRef.current) {
        setLoading(false);
      }
    }
  }

  const selectedInterval = passport?.intervals.find((iv) => Math.abs(iv.level - (passport?.interval_level ?? 0.9)) < 1e-6);

  return (
    <div>
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>Valuation Inputs</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className={`btn ${mode === "picker" ? "btn-primary" : ""}`}
              onClick={() => { invalidateResult(); setMode("picker"); }}
            >
              Universe Picker ({bonds.length})
            </button>
            <button
              type="button"
              className={`btn ${mode === "custom" ? "btn-primary" : ""}`}
              onClick={() => { invalidateResult(); setMode("custom"); }}
            >
              Custom Bond Form
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-grid">
            {mode === "picker" ? (
              <label className="field">
                Bond
                <select value={selectedBondId} onChange={(e) => { invalidateResult(); setSelectedBondId(e.target.value); }} disabled={bonds.length === 0}>
                  {bonds.map((b) => (
                    <option key={b.bond_id} value={b.bond_id}>
                      {b.bond_id} ({b.rating}, {b.sector}, {b.liquidity_tier})
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <>
                <label className="field">
                  Bond ID
                  <input value={customId} onChange={(e) => { invalidateResult(); setCustomId(e.target.value); }} required />
                </label>
                <label className="field">
                  Type
                  <select value={bondType} onChange={(e) => { invalidateResult(); setBondType(e.target.value); }}>
                    <option value="fixed">fixed</option>
                    <option value="zero">zero</option>
                    <option value="amortising">amortising</option>
                  </select>
                </label>
                <label className="field">
                  Issue Date
                  <input type="date" value={issueDate} onChange={(e) => { invalidateResult(); setIssueDate(e.target.value); }} required />
                </label>
                <label className="field">
                  Maturity Date
                  <input type="date" value={maturityDate} onChange={(e) => { invalidateResult(); setMaturityDate(e.target.value); }} required />
                </label>
                <label className="field">
                  Coupon Rate
                  <input type="number" step="0.0001" value={couponRate} onChange={(e) => { invalidateResult(); setCouponRate(e.target.value); }} required />
                </label>
                <label className="field">
                  Frequency
                  <select value={frequency} onChange={(e) => { invalidateResult(); setFrequency(e.target.value); }}>
                    <option value="0">0 (Zero)</option>
                    <option value="1">1 (Annual)</option>
                    <option value="2">2 (Semi)</option>
                    <option value="4">4 (Quarterly)</option>
                    <option value="12">12 (Monthly)</option>
                  </select>
                </label>
                <label className="field">
                  Day Count
                  <select value={dayCount} onChange={(e) => { invalidateResult(); setDayCount(e.target.value); }}>
                    <option value="ACT/365F">ACT/365F</option>
                    <option value="30/360">30/360</option>
                    <option value="ACT/ACT_ISDA">ACT/ACT_ISDA</option>
                  </select>
                </label>
                <label className="field">
                  Sector
                  <select value={sector} onChange={(e) => { invalidateResult(); setSector(e.target.value); }}>
                    <option value="Financials">Financials</option>
                    <option value="Utilities">Utilities</option>
                    <option value="Industrials">Industrials</option>
                    <option value="Energy">Energy</option>
                    <option value="Tech">Tech</option>
                  </select>
                </label>
                <label className="field">
                  Issuer ID
                  <input value={issuerId} onChange={(e) => { invalidateResult(); setIssuerId(e.target.value); }} required />
                </label>
                <label className="field">
                  Rating
                  <select value={rating} onChange={(e) => { invalidateResult(); setRating(e.target.value); }}>
                    {["AAA", "AA", "A", "BBB", "BB", "B"].map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Liquidity Tier
                  <select value={tier} onChange={(e) => { invalidateResult(); setTier(e.target.value); }}>
                    <option value="liquid">liquid</option>
                    <option value="semi_liquid">semi_liquid</option>
                    <option value="illiquid">illiquid</option>
                  </select>
                </label>
              </>
            )}

            <label className="field">
              As-Of Date (ACI: {defaultAsOfDate})
              <input type="date" value={asOfDate} onChange={(e) => { invalidateResult(); setAsOfDate(e.target.value); }} required />
            </label>
            <label className="field">
              Method
              <select value={method} onChange={(e) => { invalidateResult(); setMethod(e.target.value as "conformal_aci" | "conformal_static"); }}>
                <option value="conformal_aci">conformal_aci (frozen {defaultAsOfDate})</option>
                <option value="conformal_static">conformal_static (&gt;= 2025-07-14)</option>
              </select>
            </label>
            <label className="field">
              Confidence Level
              <select value={intervalLevel} onChange={(e) => { invalidateResult(); setIntervalLevel(Number(e.target.value)); }}>
                <option value={0.8}>80%</option>
                <option value={0.9}>90%</option>
                <option value={0.95}>95%</option>
              </select>
            </label>
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Valuating..." : "Run Valuation"}
          </button>
        </form>
      </section>

      {error && (
        <div className="banner banner-bad" role="alert">
          <strong>Valuation Rejected:</strong> {error}
        </div>
      )}

      {!passport && !loading && !error && (
        <div className="card">
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            No valuation run yet. Select a bond or enter custom fields and click <strong>Run Valuation</strong>.
          </p>
        </div>
      )}

      {passport && (
        <>
          <section className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 10 }}>
              <div style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                Result for <strong style={{ color: "var(--text)" }}>{passport.bond_id}</strong> &middot; As-Of{" "}
                <strong style={{ color: "var(--text)" }}>{passport.as_of_date}</strong> &middot; Method{" "}
                <strong style={{ color: "var(--text)" }}>{passport.method}</strong>
              </div>
            </div>
            {passport.decision === "MANUAL_REVIEW" && (
              <div className="indicative-hero" role="status">
                INDICATIVE ONLY — MANUAL REVIEW REQUIRED (DO NOT AUTO-QUOTE)
              </div>
            )}

            <div className="grid-3">
              <div>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  Clean Price ({passport.price_status})
                </div>
                <div className={`price-hero ${passport.decision === "MANUAL_REVIEW" ? "muted" : ""}`}>
                  {passport.point_clean_price.toFixed(4)}
                </div>
                <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }} className="num">
                  Dirty: {passport.point_dirty_price.toFixed(4)} | Accrued: {passport.accrued_interest.toFixed(4)}
                </div>
              </div>

              <div>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>Point Spread &amp; Risk</div>
                <div className={`price-hero ${passport.decision === "MANUAL_REVIEW" ? "muted" : ""}`}>
                  {passport.point_spread_bps.toFixed(2)} bps
                </div>
                <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }} className="num">
                  Baseline: {passport.baseline_spread_bps.toFixed(2)} bps | ModDur: {passport.modified_duration.toFixed(2)} | DV01: {passport.dv01.toFixed(4)}
                </div>
              </div>

              <div>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>Decision &amp; Reasons</div>
                <div style={{ margin: "6px 0" }}>
                  <DecisionBadge decision={passport.decision} />
                </div>
                <div style={{ fontSize: "0.82rem" }}>{passport.plain_reason}</div>
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: 4 }}>
                  Codes: {passport.reason_codes.join(", ")}
                </div>
              </div>
            </div>
          </section>

          <section className="card">
            <h3>Calibrated Uncertainty Intervals ({passport.method})</h3>
            {selectedInterval && selectedInterval.status === "OK" && selectedInterval.spread_lower_bps !== null && selectedInterval.spread_upper_bps !== null ? (
              <div style={{ marginBottom: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem" }} className="num">
                  <span>{selectedInterval.spread_lower_bps.toFixed(2)} bps</span>
                  <span>Point: {passport.point_spread_bps.toFixed(2)} bps ({Math.round(selectedInterval.level * 100)}%)</span>
                  <span>{selectedInterval.spread_upper_bps.toFixed(2)} bps</span>
                </div>
                <div className="interval-bar" aria-label="Selected confidence interval bar">
                  <div className="interval-fill" style={{ left: "15%", width: "70%" }} />
                  <div className="interval-point" style={{ left: "50%" }} />
                </div>
              </div>
            ) : (
              <div className="banner banner-bad">
                Selected interval is <strong>Unavailable (INSUFFICIENT_CALIBRATION)</strong>.
              </div>
            )}

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Level</th>
                    <th>Status</th>
                    <th className="num">Spread Lower (bps)</th>
                    <th className="num">Spread Upper (bps)</th>
                    <th className="num">Price Lower</th>
                    <th className="num">Price Upper</th>
                    <th>Calibration Source</th>
                  </tr>
                </thead>
                <tbody>
                  {passport.intervals.map((iv) => (
                    <tr key={iv.level}>
                      <td>{Math.round(iv.level * 100)}%</td>
                      <td>{iv.status}</td>
                      <td className="num">{iv.spread_lower_bps !== null ? iv.spread_lower_bps.toFixed(2) : "Unavailable"}</td>
                      <td className="num">{iv.spread_upper_bps !== null ? iv.spread_upper_bps.toFixed(2) : "Unavailable"}</td>
                      <td className="num">{iv.price_lower !== null ? iv.price_lower.toFixed(4) : "Unavailable"}</td>
                      <td className="num">{iv.price_upper !== null ? iv.price_upper.toFixed(4) : "Unavailable"}</td>
                      <td>{iv.calibration_source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <h3>Top Comparables ({passport.comparables.length})</h3>
            {passport.comparables.length === 0 ? (
              <p style={{ margin: 0, color: "var(--text-muted)" }}>
                No prior comparables available; baseline used the train-only rating prior.
              </p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Bond ID</th>
                      <th>Trade Date</th>
                      <th className="num">Observed Spread (bps)</th>
                      <th className="num">Rating-Adjusted (bps)</th>
                      <th className="num">Weight</th>
                    </tr>
                  </thead>
                  <tbody>
                    {passport.comparables.map((c) => (
                      <tr key={`${c.bond_id}-${c.trade_date}`}>
                        <td>{c.bond_id}</td>
                        <td>{c.trade_date}</td>
                        <td className="num">{c.observed_spread_bps.toFixed(2)}</td>
                        <td className="num">{c.adjusted_spread_bps.toFixed(2)}</td>
                        <td className="num">{c.weight.toFixed(4)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
