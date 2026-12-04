import type { ValuationPassport } from "../types";

export default function PassportView({ passport }: { passport: ValuationPassport | null }) {
  if (!passport) {
    return (
      <div className="card">
        <p style={{ margin: 0, color: "var(--text-muted)" }}>
          No valuation passport loaded yet. Run a valuation on the <strong>Valuation Desk</strong> first.
        </p>
      </div>
    );
  }

  function handleDownload() {
    if (!passport) return;
    const blob = new Blob([JSON.stringify(passport, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `passport-${passport.bond_id}-${passport.as_of_date}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div>
      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
          <h2 style={{ margin: 0 }}>Valuation Passport — {passport.bond_id}</h2>
          <button type="button" className="btn btn-primary" onClick={handleDownload}>
            Download Exact API JSON
          </button>
        </div>

        <div className="grid-3">
          <div className="card" style={{ marginBottom: 0 }}>
            <h3>Provenance &amp; Hashes</h3>
            <div style={{ fontSize: "0.84rem" }}>
              <div><strong>As-Of Date:</strong> {passport.as_of_date}</div>
              <div><strong>ACI State Date:</strong> {passport.aci_state_as_of_date}</div>
              <div><strong>Method / Level:</strong> {passport.method} / {Math.round(passport.interval_level * 100)}%</div>
              <div><strong>Data Hash:</strong> <code>{passport.data_hash}</code></div>
              <div><strong>Model Hash:</strong> <code>{passport.model_hash}</code></div>
              <div><strong>Code Hash:</strong> <code>{passport.code_version_hash}</code></div>
              <div><strong>Generated At:</strong> {passport.generated_at}</div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3>Width Drivers</h3>
            <div className="table-wrap">
              <table>
                <tbody>
                  {Object.entries(passport.width_drivers).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k}</td>
                      <td className="num">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h3>Inputs</h3>
            <div className="table-wrap">
              <table>
                <tbody>
                  {Object.entries(passport.inputs).map(([k, v]) => (
                    <tr key={k}>
                      <td>{k}</td>
                      <td className="num">{String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      <section className="card">
        <h3>Raw Passport JSON (Exact API Payload)</h3>
        <pre className="json-box">{JSON.stringify(passport, null, 2)}</pre>
      </section>
    </div>
  );
}
