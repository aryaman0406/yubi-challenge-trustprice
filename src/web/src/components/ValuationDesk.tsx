import { useEffect, useRef, useState } from "react";
import { valuateBond } from "../api";
import type { BondListItem, ValuationPassport } from "../types";

type ValuateRequest = Parameters<typeof valuateBond>[0];

interface Props {
  bonds: BondListItem[];
  defaultAsOfDate: string;
  bootReady: boolean;
  passport: ValuationPassport | null;
  onPassportChange: (p: ValuationPassport | null) => void;
}

const EXAMPLE_BONDS = ["BOND-0001", "BOND-0005", "BOND-0006"] as const;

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

function IntervalChart({ passport }: { passport: ValuationPassport }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [chartWidth, setChartWidth] = useState(640);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => {
      const w = Math.round(el.getBoundingClientRect().width);
      if (w > 0) setChartWidth(w);
    };
    update();
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(update);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  const available = [...passport.intervals]
    .filter(
      (iv) =>
        iv.status === "OK" &&
        iv.spread_lower_bps !== null &&
        iv.spread_upper_bps !== null &&
        Number.isFinite(iv.spread_lower_bps) &&
        Number.isFinite(iv.spread_upper_bps)
    )
    .sort((a, b) => b.level - a.level); // 95%, 90%, 80%

  const unavailable = passport.intervals.filter(
    (iv) => iv.status !== "OK" || iv.spread_lower_bps === null || iv.spread_upper_bps === null
  );

  if (available.length === 0) {
    return (
      <div ref={containerRef} className="banner banner-bad" role="status">
        All interval levels are <strong>Unavailable (INSUFFICIENT_CALIBRATION)</strong> and are not drawn.
      </div>
    );
  }

  const allVals = [passport.point_spread_bps];
  for (const iv of available) {
    allVals.push(iv.spread_lower_bps as number, iv.spread_upper_bps as number);
  }
  const rawMin = Math.min(...allVals);
  const rawMax = Math.max(...allVals);
  const span = Math.max(10, rawMax - rawMin);
  const pad = span * 0.08;
  const domMin = rawMin - pad;
  const domMax = rawMax + pad;

  const width = Math.max(260, chartWidth);
  const leftPad = 42;
  const rightPad = 12;
  const plotW = Math.max(120, width - leftPad - rightPad);
  const toX = (v: number) => leftPad + ((v - domMin) / (domMax - domMin)) * plotW;

  const tickFracs = width < 460 ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1];
  const ticks = tickFracs.map((t) => domMin + t * (domMax - domMin));
  const ptX = toX(passport.point_spread_bps);
  const labelHalf = 58;
  const labelX = Math.min(Math.max(ptX, leftPad + labelHalf), width - rightPad - labelHalf);
  const rowHeight = 28;
  const topY = 32;
  const axisY = topY + available.length * rowHeight + 10;
  const svgH = axisY + 24;

  return (
    <div ref={containerRef} style={{ width: "100%" }}>
      {unavailable.length > 0 && (
        <div className="banner banner-warn" role="status" style={{ marginBottom: 10 }}>
          Unavailable interval level(s) not drawn:{" "}
          {unavailable.map((u) => `${Math.round(u.level * 100)}% (${u.status})`).join(", ")}.
        </div>
      )}
      <svg
        viewBox={`0 0 ${width} ${svgH}`}
        width={width}
        height={svgH}
        role="img"
        aria-label="Nested uncertainty intervals on shared spread axis"
        style={{ display: "block", width: "100%", height: "auto" }}
      >
        {/* Point label at top */}
        <text
          x={labelX}
          y={15}
          textAnchor="middle"
          fill="var(--text)"
          fontSize="12"
          fontWeight="700"
          style={{ fontVariantNumeric: "tabular-nums" }}
        >
          Point: {passport.point_spread_bps.toFixed(2)} bps
        </text>

        {/* Grid lines */}
        {ticks.map((tk, i) => {
          const x = toX(tk);
          return (
            <g key={i}>
              <line x1={x} y1={topY - 4} x2={x} y2={axisY} stroke="var(--border)" strokeDasharray="3 3" strokeWidth="1" />
              <text
                x={x}
                y={axisY + 16}
                textAnchor={i === 0 ? "start" : i === ticks.length - 1 ? "end" : "middle"}
                fill="var(--text-muted)"
                fontSize="11"
                style={{ fontVariantNumeric: "tabular-nums" }}
              >
                {tk.toFixed(0)}
              </text>
            </g>
          );
        })}

        {/* Baseline axis */}
        <line x1={leftPad} y1={axisY} x2={width - rightPad} y2={axisY} stroke="var(--border)" strokeWidth="1.5" />

        {/* Interval bars */}
        {available.map((iv, idx) => {
          const y = topY + idx * rowHeight;
          const x1 = toX(iv.spread_lower_bps as number);
          const x2 = toX(iv.spread_upper_bps as number);
          const barW = Math.max(2, x2 - x1);
          const isSelected = Math.abs(iv.level - passport.interval_level) < 1e-6;
          const opacity = iv.level >= 0.94 ? 0.28 : iv.level >= 0.89 ? 0.5 : 0.78;
          return (
            <g key={iv.level}>
              <text
                x={leftPad - 8}
                y={y + 15}
                textAnchor="end"
                fill="var(--text)"
                fontSize="12"
                fontWeight={isSelected ? "700" : "600"}
              >
                {Math.round(iv.level * 100)}%
              </text>
              <rect
                x={x1}
                y={y + 3}
                width={barW}
                height={16}
                rx={3}
                fill="var(--accent)"
                fillOpacity={opacity}
                stroke={isSelected ? "var(--text)" : "none"}
                strokeWidth={isSelected ? 1.5 : 0}
              />
            </g>
          );
        })}

        {/* Point spread marker */}
        <line x1={ptX} y1={22} x2={ptX} y2={axisY} stroke="var(--text)" strokeWidth="2.5" />
      </svg>
    </div>
  );
}

export default function ValuationDesk({
  bonds,
  defaultAsOfDate,
  bootReady,
  passport,
  onPassportChange,
}: Props) {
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
  const hasAutoValuedRef = useRef(false);

  function invalidateResult() {
    reqIdRef.current += 1;
    onPassportChange(null);
    setError(null);
    setLoading(false);
  }

  async function executeValuation(payload: ValuateRequest) {
    const reqId = ++reqIdRef.current;
    onPassportChange(null);
    setLoading(true);
    setError(null);
    try {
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

  useEffect(() => {
    if (!bootReady || hasAutoValuedRef.current) return;
    hasAutoValuedRef.current = true;
    // Never overwrite a valuation the user already started
    if (reqIdRef.current !== 0) return;

    const initialBond = bonds.some((b) => b.bond_id === "BOND-0005")
      ? "BOND-0005"
      : bonds[0]?.bond_id ?? "";
    if (!initialBond) return;

    setSelectedBondId(initialBond);
    setAsOfDate(defaultAsOfDate);
    void executeValuation({
      bond_id: initialBond,
      as_of_date: defaultAsOfDate || undefined,
      method: "conformal_aci",
      interval_level: 0.9,
    });
  }, [bootReady, bonds, defaultAsOfDate]);

  function handleExampleClick(bid: string) {
    setMode("picker");
    setSelectedBondId(bid);
    setAsOfDate(defaultAsOfDate);
    setMethod("conformal_aci");
    setIntervalLevel(0.9);
    void executeValuation({
      bond_id: bid,
      as_of_date: defaultAsOfDate || undefined,
      method: "conformal_aci",
      interval_level: 0.9,
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const payload: ValuateRequest =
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
    await executeValuation(payload);
  }

  const bannerCls =
    passport?.decision === "QUOTE"
      ? "decision-banner decision-banner-quote"
      : passport?.decision === "QUOTE_WITH_CAUTION"
      ? "decision-banner decision-banner-caution"
      : "decision-banner decision-banner-review";

  return (
    <div className="desk-layout">
      <aside className="desk-sidebar">
        <section className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
            <h2 style={{ margin: 0 }}>Valuation Inputs</h2>
          </div>

          <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", fontWeight: 600, marginBottom: 6 }}>
            Quick Examples
          </div>
          <div className="example-row">
            {EXAMPLE_BONDS.map((bid) => (
              <button
                key={bid}
                type="button"
                className="btn btn-sm"
                disabled={!bonds.some((b) => b.bond_id === bid)}
                onClick={() => handleExampleClick(bid)}
              >
                {bid}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", gap: 6, marginBottom: 12, flexWrap: "wrap" }}>
            <button
              type="button"
              className={`btn btn-sm ${mode === "picker" ? "btn-primary" : ""}`}
              onClick={() => {
                invalidateResult();
                setMode("picker");
              }}
            >
              Universe ({bonds.length})
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === "custom" ? "btn-primary" : ""}`}
              onClick={() => {
                invalidateResult();
                setMode("custom");
              }}
            >
              Custom Bond
            </button>
          </div>

          <form onSubmit={handleSubmit}>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 14 }}>
              {mode === "picker" ? (
                <label className="field">
                  Bond
                  <select
                    value={selectedBondId}
                    onChange={(e) => {
                      invalidateResult();
                      setSelectedBondId(e.target.value);
                    }}
                    disabled={bonds.length === 0}
                  >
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
                <input
                  type="date"
                  value={asOfDate}
                  onChange={(e) => {
                    invalidateResult();
                    setAsOfDate(e.target.value);
                  }}
                  required
                />
              </label>
              <label className="field">
                Method
                <select
                  value={method}
                  onChange={(e) => {
                    invalidateResult();
                    setMethod(e.target.value as "conformal_aci" | "conformal_static");
                  }}
                >
                  <option value="conformal_aci">conformal_aci (frozen {defaultAsOfDate})</option>
                  <option value="conformal_static">conformal_static (&gt;= 2025-07-14)</option>
                </select>
              </label>
              <label className="field">
                Confidence Level
                <select
                  value={intervalLevel}
                  onChange={(e) => {
                    invalidateResult();
                    setIntervalLevel(Number(e.target.value));
                  }}
                >
                  <option value={0.8}>80%</option>
                  <option value={0.9}>90%</option>
                  <option value={0.95}>95%</option>
                </select>
              </label>
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={loading}>
              {loading ? "Valuating..." : "Run Valuation"}
            </button>
          </form>
        </section>
      </aside>

      <div className="desk-main">
        {error && (
          <div className="banner banner-bad" role="alert">
            <strong>Valuation Rejected:</strong> {error}
          </div>
        )}

        {loading && !passport && !error && (
          <div className="card" role="status">
            <p style={{ margin: 0, color: "var(--text-muted)" }}>Running bond valuation and calibration...</p>
          </div>
        )}

        {!passport && !loading && !error && (
          <div className="card">
            <p style={{ margin: 0, color: "var(--text-muted)" }}>
              Select a bond or custom terms and click <strong>Run Valuation</strong>.
            </p>
          </div>
        )}

        {passport && (
          <>
            <section className="card">
              {/* 1. Large decision banner with plain-language reason */}
              <div className={bannerCls} role="status">
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
                    <DecisionBadge decision={passport.decision} />
                    <span style={{ fontSize: "0.84rem", fontWeight: 600 }}>
                      {passport.bond_id} &middot; {passport.as_of_date} &middot; {passport.method}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.92rem", fontWeight: 600 }}>{passport.plain_reason}</div>
                </div>
                {passport.decision === "MANUAL_REVIEW" && (
                  <span style={{ fontWeight: 800, fontSize: "0.9rem", letterSpacing: "0.02em" }}>
                    INDICATIVE ONLY
                  </span>
                )}
              </div>

              {/* 2. Price & Spread */}
              <div className="grid-2">
                <div>
                  <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                    Clean Price ({passport.decision === "MANUAL_REVIEW" ? "INDICATIVE ONLY" : passport.price_status})
                  </div>
                  <div className={`price-hero ${passport.decision === "MANUAL_REVIEW" ? "muted" : ""}`}>
                    {passport.point_clean_price.toFixed(4)}
                  </div>
                </div>
                <div>
                  <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                    Point Spread ({Math.round(passport.interval_level * 100)}% target)
                  </div>
                  <div className={`price-hero ${passport.decision === "MANUAL_REVIEW" ? "muted" : ""}`}>
                    {passport.point_spread_bps.toFixed(2)} bps
                  </div>
                </div>
              </div>

              {/* 4. Metrics strip (rendered inside summary card below price/spread, or after chart — let's keep chart next and metrics below chart!) */}
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 6 }}>
                Codes: {passport.reason_codes.join(", ")}
              </div>
            </section>

            {/* 3. Shared-axis Uncertainty Chart & Intervals */}
            <section className="card">
              <h3>Calibrated Uncertainty Intervals ({passport.method})</h3>
              <IntervalChart passport={passport} />
              <div className="table-wrap" style={{ marginTop: 12 }}>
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

            {/* 4. Metrics */}
            <section className="card">
              <h3>Valuation &amp; Risk Metrics</h3>
              <div className="metric-strip" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                <div>
                  <div className="metric-item-label">Dirty Price</div>
                  <div className="metric-item-val">{passport.point_dirty_price.toFixed(4)}</div>
                </div>
                <div>
                  <div className="metric-item-label">Accrued Interest</div>
                  <div className="metric-item-val">{passport.accrued_interest.toFixed(4)}</div>
                </div>
                <div>
                  <div className="metric-item-label">Baseline Spread</div>
                  <div className="metric-item-val">{passport.baseline_spread_bps.toFixed(2)} bps</div>
                </div>
                <div>
                  <div className="metric-item-label">Modified Duration</div>
                  <div className="metric-item-val">{passport.modified_duration.toFixed(2)}</div>
                </div>
                <div>
                  <div className="metric-item-label">DV01</div>
                  <div className="metric-item-val">{passport.dv01.toFixed(4)}</div>
                </div>
              </div>
            </section>

            {/* 5. Comparables */}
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
    </div>
  );
}
