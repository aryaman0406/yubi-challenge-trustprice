import { useEffect, useState } from "react";

interface HealthResponse {
  status: string;
  service: string;
  version: string;
  data_mode: string;
}

export default function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json() as Promise<HealthResponse>;
      })
      .then(setHealth)
      .catch((err: unknown) => setError(String(err)));
  }, []);

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", maxWidth: 720, margin: "48px auto", padding: "0 16px" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1 style={{ margin: 0 }}>TrustPrice</h1>
        <span style={{ fontSize: 12, padding: "4px 8px", border: "1px solid #cbd5e1", borderRadius: 4 }}>
          SYNTHETIC DEMO DATA
        </span>
      </header>
      <p style={{ color: "#475569" }}>
        Illiquid Asset Valuation &amp; Uncertainty Calibration — Skeleton UI (Step 1)
      </p>
      <section style={{ padding: 16, border: "1px solid #e2e8f0", borderRadius: 6 }}>
        <strong>API Health:</strong>{" "}
        {error ? (
          <span style={{ color: "#b91c1c" }}>Error ({error})</span>
        ) : health ? (
          <span style={{ color: "#15803d" }}>
            {health.status} ({health.service} v{health.version}, mode={health.data_mode})
          </span>
        ) : (
          <span>Checking...</span>
        )}
      </section>
    </main>
  );
}
