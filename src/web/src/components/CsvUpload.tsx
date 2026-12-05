import { useRef, useState } from "react";
import { uploadBatchCsv } from "../api";
import type { BatchResponse } from "../types";
import { DecisionBadge } from "./ValuationDesk";

export default function CsvUpload({ defaultAsOfDate }: { defaultAsOfDate: string }) {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<BatchResponse | null>(null);
  const reqIdRef = useRef(0);

  function handleDownloadSample() {
    const dt = defaultAsOfDate || "2025-12-30";
    const sample = [
      "bond_id,bond_type,issue_date,maturity_date,coupon_rate,frequency,day_count,face_value,sector,issuer_id,rating,as_of_date,method,liquidity_tier,interval_level",
      `SAMPLE-FIX,fixed,2024-01-15,2029-01-15,0.055,2,ACT/365F,100,Financials,SAMPLE-ISS-1,A,${dt},conformal_aci,liquid,0.90`,
      `SAMPLE-ZERO,zero,2024-03-01,2028-03-01,0.0,0,ACT/365F,100,Energy,SAMPLE-ISS-2,BBB,${dt},conformal_aci,semi_liquid,0.90`,
      `SAMPLE-AMORT,amortising,2024-06-01,2028-06-01,0.065,2,30/360,100,Industrials,SAMPLE-ISS-3,BB,${dt},conformal_aci,illiquid,0.90`,
    ].join("\n");
    const blob = new Blob([sample], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "trustprice_sample_batch.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    const reqId = ++reqIdRef.current;
    setResult(null);
    setLoading(true);
    setError(null);
    try {
      const res = await uploadBatchCsv(file);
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

  return (
    <div>
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>Batch CSV Valuation (Max 2 MB / 5,000 Rows)</h2>
          <button type="button" className="btn" onClick={handleDownloadSample}>
            Download Valid Sample CSV
          </button>
        </div>

        <form onSubmit={handleUpload} style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <input
            type="file"
            accept=".csv,text/csv"
            aria-label="Upload batch CSV file"
            onChange={(e) => {
              reqIdRef.current += 1;
              setResult(null);
              setError(null);
              setLoading(false);
              setFile(e.target.files?.[0] ?? null);
            }}
          />
          <button type="submit" className="btn btn-primary" disabled={!file || loading}>
            {loading ? "Processing..." : "Upload & Valuate"}
          </button>
        </form>
        <p style={{ fontSize: "0.82rem", color: "var(--text-muted)", margin: "10px 0 0" }}>
          All dates (<code>issue_date</code>, <code>maturity_date</code>, <code>as_of_date</code>) must use{" "}
          <code>YYYY-MM-DD</code> format.
        </p>
      </section>

      {error && (
        <div className="banner banner-bad" role="alert">
          <strong>Upload Failed:</strong> {error}
        </div>
      )}

      {!result && !loading && !error && (
        <div className="card">
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            Download the sample CSV or choose your own CSV file to run batch valuation.
          </p>
        </div>
      )}

      {result && (
        <>
          <div
            className={`banner ${
              result.processed_count === 0
                ? "banner-bad"
                : result.error_count > 0
                ? "banner-warn"
                : "banner-ok"
            }`}
          >
            Processed <strong>{result.processed_count}</strong> bond(s); rejected{" "}
            <strong>{result.error_count}</strong> row(s).
          </div>

          {result.errors.length > 0 && (
            <section className="card">
              <h3>Row-Level Validation Errors ({result.errors.length})</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th className="num">Row</th>
                      <th>Field</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.errors.map((err, idx) => (
                      <tr key={`${err.row_number}-${idx}`}>
                        <td className="num">{err.row_number}</td>
                        <td>{err.field}</td>
                        <td>{err.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {result.passports.length > 0 && (
            <section className="card">
              <h3>Batch Valuations ({result.passports.length})</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Bond ID</th>
                      <th>As-Of</th>
                      <th className="num">Clean Price</th>
                      <th>Price Status</th>
                      <th className="num">Spread (bps)</th>
                      <th>Decision</th>
                      <th>Reasons</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.passports.map((p) => (
                      <tr key={`${p.bond_id}-${p.as_of_date}`}>
                        <td>{p.bond_id}</td>
                        <td>{p.as_of_date}</td>
                        <td className="num">{p.point_clean_price.toFixed(4)}</td>
                        <td>{p.price_status}</td>
                        <td className="num">{p.point_spread_bps.toFixed(2)}</td>
                        <td><DecisionBadge decision={p.decision} /></td>
                        <td>{p.reason_codes.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
