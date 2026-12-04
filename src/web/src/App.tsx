import { useEffect, useState } from "react";
import { fetchBonds, fetchHealth, fetchModelHealth } from "./api";
import CsvUpload from "./components/CsvUpload";
import ModelHealth from "./components/ModelHealth";
import PassportView from "./components/PassportView";
import StressLab from "./components/StressLab";
import ValuationDesk from "./components/ValuationDesk";
import type { BondListItem, HealthResponse, ModelHealthResponse, ValuationPassport } from "./types";

type TabId = "desk" | "passport" | "stress" | "health" | "csv";

const TABS: { id: TabId; label: string }[] = [
  { id: "desk", label: "Valuation Desk" },
  { id: "passport", label: "Passport" },
  { id: "stress", label: "Stress Lab" },
  { id: "health", label: "Model Health" },
  { id: "csv", label: "CSV Upload" },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("desk");
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("trustprice_theme");
    return saved === "dark" ? "dark" : "light";
  });

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [bonds, setBonds] = useState<BondListItem[]>([]);
  const [defaultAsOfDate, setDefaultAsOfDate] = useState<string>("2025-12-30");
  const [modelHealth, setModelHealth] = useState<ModelHealthResponse | null>(null);
  const [passport, setPassport] = useState<ValuationPassport | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [bootLoading, setBootLoading] = useState<boolean>(true);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("trustprice_theme", theme);
  }, [theme]);

  useEffect(() => {
    let active = true;
    Promise.all([fetchHealth(), fetchBonds(), fetchModelHealth()])
      .then(([h, b, mh]) => {
        if (!active) return;
        setHealth(h);
        setBonds(b.bonds);
        setDefaultAsOfDate(b.aci_state_as_of_date);
        setModelHealth(mh);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setBootError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (active) setBootLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  function handleTabKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      setTab(TABS[(idx + 1) % TABS.length].id);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setTab(TABS[(idx - 1 + TABS.length) % TABS.length].id);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <h1>TrustPrice</h1>
          <p>Illiquid Fixed-Income Valuation &amp; Conformal Uncertainty Desk</p>
        </div>

        <div className="topbar-controls">
          <span className="pill pill-synthetic" role="note">
            SYNTHETIC DEMO DATA
          </span>
          <span className="pill">
            {bootLoading
              ? "API: Connecting..."
              : health?.ready
              ? `API: Ready (${health.aci_state_as_of_date ?? ""})`
              : "API: Unavailable"}
          </span>
          <button
            type="button"
            className="btn"
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}
          >
            Theme: {theme === "light" ? "Light" : "Dark"}
          </button>
        </div>
      </header>

      {bootError && (
        <div className="banner banner-bad" role="alert">
          <strong>Backend Connection Error:</strong> {bootError}
        </div>
      )}

      <nav className="tabs" role="tablist" aria-label="TrustPrice Views">
        {TABS.map((t, idx) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            className="tab-btn"
            onClick={() => setTab(t.id)}
            onKeyDown={(e) => handleTabKeyDown(e, idx)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <main id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {tab === "desk" && (
          <ValuationDesk
            bonds={bonds}
            defaultAsOfDate={defaultAsOfDate}
            passport={passport}
            onPassportChange={setPassport}
          />
        )}
        {tab === "passport" && <PassportView passport={passport} />}
        {tab === "stress" && <StressLab bonds={bonds} defaultAsOfDate={defaultAsOfDate} />}
        {tab === "health" && <ModelHealth health={modelHealth} />}
        {tab === "csv" && <CsvUpload defaultAsOfDate={defaultAsOfDate} />}
      </main>
    </div>
  );
}
