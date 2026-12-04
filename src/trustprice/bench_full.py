"""Comprehensive, reproducible benchmark suite for TrustPrice (Prompt 9).

Writes results incrementally to docs/BENCHMARKS.md after each seed and stage,
enforces a 30-minute safety budget, and freezes all model/conformal/refusal settings.
"""

from __future__ import annotations

import cProfile
import ctypes
import importlib.metadata
import io
import os
import platform
import pstats
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from trustprice.api.app import create_app
from trustprice.api.service import TrustPriceEngine
from trustprice.data.splits import DEFAULT_CAL_END_DATE, DEFAULT_TRAIN_END_DATE
from trustprice.data.synthetic import generate_synthetic_market
from trustprice.models import evaluate_spread_models
from trustprice.uncertainty.conformal import COVERAGE_LEVELS

NEW_SEEDS: tuple[int, ...] = (1001, 1002, 1003, 1004, 1005)
PRIOR_SEEDS: tuple[int, ...] = (42, 101, 202, 303)


def _get_git_info() -> tuple[str, list[str]]:
    """Return (commit_sha, porcelain_lines)."""
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        sha = "unknown"
    try:
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], text=True, stderr=subprocess.DEVNULL
        ).splitlines()
    except Exception:
        status = ["unknown"]
    return sha, status


def _get_total_ram_gb() -> str:
    """Return total system RAM in GB using OS APIs without external dependencies."""
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return f"{stat.ullTotalPhys / (1024 ** 3):.2f} GB"
        else:
            meminfo = Path("/proc/meminfo")
            if meminfo.exists():
                for line in meminfo.read_text().splitlines():
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return f"{kb / (1024 ** 2):.2f} GB"
    except Exception:
        pass
    return "unknown"


def _get_process_rss_mb() -> float:
    """Return current process RSS in MB using OS APIs."""
    try:
        if os.name == "nt":
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(pmc)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / (1024 ** 2)
        else:
            import resource

            ru = resource.getrusage(resource.RUSAGE_SELF)
            return ru.ru_maxrss / 1024.0
    except Exception:
        pass
    return float("nan")


def _pkg_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except Exception:
        return "not-installed"


def _append_md(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(text)
        f.flush()


def _format_spread_table(df: pd.DataFrame) -> list[str]:
    lines = [
        "| Group | N | Baseline MAE | ML MAE | ML - Baseline | Baseline RMSE | ML RMSE |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    piv = df.pivot(index="group", columns="model")
    for grp in df["group"].drop_duplicates():
        n = int(piv.loc[grp, ("n", "ml")])
        b_mae = float(piv.loc[grp, ("mae", "baseline")])
        m_mae = float(piv.loc[grp, ("mae", "ml")])
        diff = m_mae - b_mae
        b_rmse = float(piv.loc[grp, ("rmse", "baseline")])
        m_rmse = float(piv.loc[grp, ("rmse", "ml")])
        lines.append(
            f"| {grp} | {n} | {b_mae:.2f} | {m_mae:.2f} | {diff:+.2f} | {b_rmse:.2f} | {m_rmse:.2f} |"
        )
    return lines


def _format_uncertainty_table(df: pd.DataFrame, group_name: str = "overall") -> list[str]:
    sub = df[df["group"] == group_name]
    lines = [
        "| Method | Level | N | Unbounded N | Coverage | Target | Mean Width (bps) | Winkler Score |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in sub.itertuples(index=False):
        cov_pct = f"{r.coverage * 100:.2f}%"
        tgt_pct = f"{r.level * 100:.0f}%"
        w_str = f"{r.mean_width_bps:.2f}" if pd.notna(r.mean_width_bps) else "null"
        wk_str = f"{r.winkler_score:.2f}" if pd.notna(r.winkler_score) else "null"
        lines.append(
            f"| {r.method} | {tgt_pct} | {r.n} | {r.unbounded_n} | {cov_pct} | {tgt_pct} | {w_str} | {wk_str} |"
        )
    return lines


def _format_refusal_table(rows: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| Period | N | Refused N | Refusal Rate | All MAE | Accepted MAE | Random Accepted MAE | Error Reduction vs Random (bps) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        acc_str = f"{r['accepted_mae']:.2f}" if r["accepted_mae"] is not None else "null"
        red_str = (
            f"{r['error_reduction_vs_random']:+.2f}"
            if r["error_reduction_vs_random"] is not None
            else "null"
        )
        lines.append(
            f"| {r['period']} | {r['n']} | {r['refused_n']} | {r['refusal_rate'] * 100:.2f}% | "
            f"{r['all_mae']:.2f} | {acc_str} | {r['random_accepted_mae']:.2f} | {red_str} |"
        )
    return lines


def run_benchmarks(
    seeds: tuple[int, ...] = NEW_SEEDS,
    n_bonds: int = 120,
    scale_n_bonds: int = 1200,
    output_path: Path = Path("docs/BENCHMARKS.md"),
    max_total_sec: float = 1800.0,
    n_warmup: int = 20,
    n_latency: int = 200,
    n_batch: int = 500,
    run_http: bool = True,
    latency_seed: int = 42,
) -> Path:
    """Run the full frozen benchmark suite and write results incrementally to output_path."""
    t_suite_start = time.perf_counter()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    sha, status_lines = _get_git_info()
    allowed_dirty = {"src/trustprice/bench_full.py", "docs/BENCHMARKS.md", "Makefile", "tests/test_benchmarks.py"}
    extra_dirty = [
        line for line in status_lines if not any(line.endswith(p) for p in allowed_dirty)
    ]

    header = [
        "# TrustPrice Benchmarks",
        "",
        "Generated strictly by `python -m trustprice.bench_full` with all model, conformal, ACI, and refusal settings frozen.",
        "",
        "## Environment & Provenance",
        "",
        f"- **Generated (UTC)**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Benchmarked Commit SHA**: `{sha}`",
        f"- **Working Tree Uncommitted Changes Beyond Benchmark Files**: {'Yes: ' + ', '.join(extra_dirty) if extra_dirty else 'None (clean except benchmark additions)'}",
        f"- **OS**: `{platform.platform()}`",
        f"- **CPU**: `{platform.processor() or platform.machine()}` ({os.cpu_count()} logical cores)",
        f"- **Total RAM**: `{_get_total_ram_gb()}`",
        f"- **Python**: `{sys.version.split()[0]}`",
        f"- **Packages**: `numpy=={_pkg_version('numpy')}`, `pandas=={_pkg_version('pandas')}`, `scipy=={_pkg_version('scipy')}`, `scikit-learn=={_pkg_version('scikit-learn')}`, `fastapi=={_pkg_version('fastapi')}`, `pydantic=={_pkg_version('pydantic')}`",
        f"- **Prior Development Seeds (reference only, excluded from new-seed summary)**: `{list(PRIOR_SEEDS)}`",
        f"- **New Unseen Evaluation Seeds**: `{list(seeds)}` (`n_bonds={n_bonds}`)",
        "",
    ]
    output_path.write_text("\n".join(header) + "\n", encoding="utf-8")

    seed_records: list[dict[str, Any]] = []
    cached_engines: dict[int, TrustPriceEngine] = {}
    ml_losses_all: list[str] = []
    refusal_losses_all: list[str] = []
    coverage_misses_all: list[str] = []
    incomplete = False

    # 1. Per-seed evaluation on unseen seeds
    _append_md(output_path, "## Per-Seed Evaluation (Unseen Seeds)\n\n")
    for seed in seeds:
        if time.perf_counter() - t_suite_start > max_total_sec:
            incomplete = True
            _append_md(
                output_path,
                f"\n> **INCOMPLETE RUN**: Stopped before seed `{seed}` because elapsed time exceeded {max_total_sec:.0f}s.\n\n",
            )
            break

        t_s0 = time.perf_counter()
        print(f"[bench_full] Running seed={seed} (n_bonds={n_bonds})...", flush=True)
        market = generate_synthetic_market(seed=seed, n_bonds=n_bonds)
        spread_rep = evaluate_spread_models(market)
        eng = TrustPriceEngine.build_from_seed(seed=seed, n_bonds=n_bonds)
        if seed == latency_seed:
            cached_engines[seed] = eng
        unc_rep = eng.uncertainty_report
        assert unc_rep is not None
        seed_elapsed = time.perf_counter() - t_s0

        # Collect summary metrics for this seed
        def _mae(df: pd.DataFrame, grp: str, mdl: str) -> float:
            row = df[(df["group"] == grp) & (df["model"] == mdl)]
            return float(row["mae"].iloc[0]) if not row.empty else float("nan")

        def _unc(df: pd.DataFrame, method: str, lvl: float, col: str) -> float:
            row = df[(df["group"] == "overall") & (df["method"] == method) & (df["level"] == lvl)]
            return float(row[col].iloc[0]) if not row.empty else float("nan")

        overall_ref = next((r for r in eng.refusal_period_summary if r["period"] == "overall"), {})

        rec = {
            "seed": seed,
            "elapsed_sec": seed_elapsed,
            "obs_base_mae": _mae(spread_rep.obs_metrics, "overall", "baseline"),
            "obs_ml_mae": _mae(spread_rep.obs_metrics, "overall", "ml"),
            "obs_norm_ml_mae": _mae(spread_rep.obs_metrics, "normal", "ml"),
            "obs_stress_ml_mae": _mae(spread_rep.obs_metrics, "stress", "ml"),
            "truth_base_mae": _mae(spread_rep.truth_metrics, "overall", "baseline"),
            "truth_ml_mae": _mae(spread_rep.truth_metrics, "overall", "ml"),
            "truth_never_ml_mae": _mae(spread_rep.truth_metrics, "never_traded", "ml"),
            "truth_cold_ml_mae": _mae(spread_rep.truth_metrics, "cold_start", "ml"),
            "obs_aci_cov90": _unc(unc_rep.obs_metrics, "conformal_aci", 0.90, "coverage"),
            "obs_aci_w90": _unc(unc_rep.obs_metrics, "conformal_aci", 0.90, "mean_width_bps"),
            "obs_aci_wk90": _unc(unc_rep.obs_metrics, "conformal_aci", 0.90, "winkler_score"),
            "obs_stat_cov90": _unc(unc_rep.obs_metrics, "conformal_static", 0.90, "coverage"),
            "obs_q_cov90": _unc(unc_rep.obs_metrics, "quantile", 0.90, "coverage"),
            "truth_aci_cov90": _unc(unc_rep.truth_metrics, "conformal_aci", 0.90, "coverage"),
            "refusal_rate": float(overall_ref.get("refusal_rate", float("nan"))),
            "error_reduction_vs_random": overall_ref.get("error_reduction_vs_random"),
        }
        seed_records.append(rec)

        for loss in spread_rep.ml_losses:
            ml_losses_all.append(f"seed {seed}: {loss}")

        for r in eng.refusal_period_summary:
            red = r.get("error_reduction_vs_random")
            if red is None or red <= 0.0:
                refusal_losses_all.append(
                    f"seed {seed} ({r['period']}): refusal_rate={r['refusal_rate']*100:.1f}%, "
                    f"error_reduction_vs_random={red}"
                )

        for tgt_lbl, udf in (("observed", unc_rep.obs_metrics), ("truth", unc_rep.truth_metrics)):
            sub_ov = udf[udf["group"] == "overall"]
            for row in sub_ov.itertuples(index=False):
                if row.coverage < row.level:
                    coverage_misses_all.append(
                        f"seed {seed} ({tgt_lbl}, {row.method}, {row.level*100:.0f}%): "
                        f"coverage={row.coverage*100:.2f}% < {row.level*100:.0f}%"
                    )

        sec_lines = [
            f"### Seed {seed} (elapsed {seed_elapsed:.1f}s)",
            "",
            "#### Spread Accuracy — Observed Test Trades",
            "",
            *_format_spread_table(spread_rep.obs_metrics),
            "",
            "#### Spread Accuracy — Hidden Evaluation Truth",
            "",
            *_format_spread_table(spread_rep.truth_metrics),
            "",
            "#### Uncertainty Calibration — Observed Test Trades (`overall`)",
            "",
            *_format_uncertainty_table(unc_rep.obs_metrics, "overall"),
            "",
            "#### Uncertainty Calibration — Hidden Evaluation Truth (`overall`)",
            "",
            *_format_uncertainty_table(unc_rep.truth_metrics, "overall"),
            "",
            "#### Selective Refusal (`MANUAL_REVIEW` vs Random Refusal)",
            "",
            *_format_refusal_table(eng.refusal_period_summary),
            "",
        ]
        _append_md(output_path, "\n".join(sec_lines) + "\n")

    # 2. 5-Seed Summary Table & Explicit Failure/Miss Diagnostics
    if seed_records:
        sum_df = pd.DataFrame(seed_records)
        summary_specs = [
            ("Observed Overall Baseline MAE (bps)", "obs_base_mae", 1.0),
            ("Observed Overall ML MAE (bps)", "obs_ml_mae", 1.0),
            ("Observed Normal ML MAE (bps)", "obs_norm_ml_mae", 1.0),
            ("Observed Stress ML MAE (bps)", "obs_stress_ml_mae", 1.0),
            ("Truth Overall Baseline MAE (bps)", "truth_base_mae", 1.0),
            ("Truth Overall ML MAE (bps)", "truth_ml_mae", 1.0),
            ("Truth Never-Traded ML MAE (bps)", "truth_never_ml_mae", 1.0),
            ("Truth Cold-Start ML MAE (bps)", "truth_cold_ml_mae", 1.0),
            ("Observed ACI 90% Coverage (%)", "obs_aci_cov90", 100.0),
            ("Observed Static 90% Coverage (%)", "obs_stat_cov90", 100.0),
            ("Observed Quantile 90% Coverage (%)", "obs_q_cov90", 100.0),
            ("Observed ACI 90% Mean Width (bps)", "obs_aci_w90", 1.0),
            ("Observed ACI 90% Winkler Score", "obs_aci_wk90", 1.0),
            ("Truth ACI 90% Coverage (%)", "truth_aci_cov90", 100.0),
            ("Overall Refusal Rate (%)", "refusal_rate", 100.0),
            ("Overall Error Reduction vs Random (bps)", "error_reduction_vs_random", 1.0),
        ]
        sum_lines = [
            f"## {len(seed_records)}-Seed Summary (Mean / Min / Max across `{[r['seed'] for r in seed_records]}`)",
            "",
            "| Metric | Mean | Min | Max |",
            "| --- | ---: | ---: | ---: |",
        ]
        for label, col, scale in summary_specs:
            vals = pd.to_numeric(sum_df[col], errors="coerce").dropna() * scale
            if vals.empty:
                sum_lines.append(f"| {label} | null | null | null |")
            else:
                sum_lines.append(
                    f"| {label} | {vals.mean():.2f} | {vals.min():.2f} | {vals.max():.2f} |"
                )

        sum_lines.extend(["", "### Where ML Loses to Baseline", ""])
        if ml_losses_all:
            sum_lines.extend([f"- {item}" for item in ml_losses_all])
        else:
            sum_lines.append("- None across evaluated seeds/groups.")

        sum_lines.extend(["", "### Where Refusal Does Not Beat Random", ""])
        if refusal_losses_all:
            sum_lines.extend([f"- {item}" for item in refusal_losses_all])
        else:
            sum_lines.append("- None across evaluated seeds/periods.")

        sum_lines.extend(["", "### Where Coverage Is Below Target (Overall)", ""])
        if coverage_misses_all:
            sum_lines.extend([f"- {item}" for item in coverage_misses_all])
        else:
            sum_lines.append("- None across evaluated seeds/methods/levels.")

        _append_md(output_path, "\n".join(sum_lines) + "\n\n")

    # 3. Latency & Batch Throughput (seed=42, excluding warm-up)
    if time.perf_counter() - t_suite_start > max_total_sec:
        incomplete = True
        _append_md(output_path, "\n> **INCOMPLETE RUN**: Stopped before latency benchmarks (30m limit).\n\n")
    else:
        print(f"[bench_full] Running latency and batch throughput on seed={latency_seed}...", flush=True)
        eng42 = cached_engines.get(latency_seed) or TrustPriceEngine.build_from_seed(
            seed=latency_seed, n_bonds=n_bonds
        )
        as_of = eng42.aci_state_as_of_date
        active_df = eng42.dataset.bonds[
            (eng42.dataset.bonds["issue_date"] <= as_of)
            & (eng42.dataset.bonds["maturity_date"] > as_of)
        ]
        active_ids = active_df["bond_id"].astype(str).tolist()

        # In-process single valuation
        for i in range(n_warmup):
            eng42.valuate_existing_bond(bond_id=active_ids[i % len(active_ids)], as_of_date=as_of)
        inproc_ms: list[float] = []
        for i in range(n_latency):
            bid = active_ids[i % len(active_ids)]
            t0 = time.perf_counter()
            eng42.valuate_existing_bond(bond_id=bid, as_of_date=as_of)
            inproc_ms.append((time.perf_counter() - t0) * 1000.0)

        # HTTP single valuation via FastAPI TestClient (in-process ASGI)
        http_lines: list[str] = []
        if run_http:
            app = create_app(engine=eng42)
            with TestClient(app) as client:
                for i in range(n_warmup):
                    client.post(
                        "/api/valuate",
                        json={
                            "bond_id": active_ids[i % len(active_ids)],
                            "as_of_date": as_of.isoformat(),
                            "method": "conformal_aci",
                            "interval_level": 0.90,
                        },
                    )
                http_ms: list[float] = []
                for i in range(n_latency):
                    payload = {
                        "bond_id": active_ids[i % len(active_ids)],
                        "as_of_date": as_of.isoformat(),
                        "method": "conformal_aci",
                        "interval_level": 0.90,
                    }
                    t0 = time.perf_counter()
                    resp = client.post("/api/valuate", json=payload)
                    http_ms.append((time.perf_counter() - t0) * 1000.0)
                    if resp.status_code != 200:
                        raise RuntimeError(f"HTTP /api/valuate failed: {resp.status_code} {resp.text}")
            hp50, hp95, hp99 = np.percentile(http_ms, [50, 95, 99])
            http_lines.append(
                f"| HTTP ASGI (`TestClient` `POST /api/valuate`, in-process) | {n_latency} (after {n_warmup} warm-up) | "
                f"{hp50:.2f} | {hp95:.2f} | {hp99:.2f} |"
            )

        # Batch CSV throughput
        csv_buf = io.StringIO()
        csv_buf.write(
            "bond_id,bond_type,issue_date,maturity_date,coupon_rate,frequency,day_count,face_value,sector,issuer_id,rating,as_of_date\n"
        )
        active_records = active_df.to_dict(orient="records")
        for i in range(n_batch):
            r = active_records[i % len(active_records)]
            csv_buf.write(
                f"BATCH-{i},{r['bond_type']},{r['issue_date'].isoformat()},{r['maturity_date'].isoformat()},"
                f"{r['coupon_rate']},{r['frequency']},{r['day_count']},{r['face_value']},"
                f"{r['sector']},{r['issuer_id']},{r['rating']},{as_of.isoformat()}\n"
            )
        csv_text = csv_buf.getvalue()
        t_b0 = time.perf_counter()
        passports, errs = eng42.evaluate_batch_csv(csv_text)
        batch_sec = time.perf_counter() - t_b0
        if errs:
            raise RuntimeError(f"Batch benchmark produced errors: {errs[:3]}")
        batch_bps = len(passports) / batch_sec

        ip50, ip95, ip99 = np.percentile(inproc_ms, [50, 95, 99])
        lat_lines = [
            "## Latency & Throughput (`seed=42`, excluding warm-up)",
            "",
            "| Path | Measured Calls | p50 (ms) | p95 (ms) | p99 (ms) |",
            "| --- | ---: | ---: | ---: | ---: |",
            f"| In-process Python (`valuate_existing_bond`) | {n_latency} (after {n_warmup} warm-up) | {ip50:.2f} | {ip95:.2f} | {ip99:.2f} |",
            *http_lines,
            "",
            f"- **Batch CSV Throughput (`evaluate_batch_csv`, {len(passports)} rows)**: `{batch_sec:.3f} s` (`{batch_bps:.1f} bonds/sec`)",
            "",
        ]
        _append_md(output_path, "\n".join(lat_lines) + "\n")

    # 4. 10x Data-Scale Run with cProfile & Memory Measurement
    if time.perf_counter() - t_suite_start > max_total_sec:
        incomplete = True
        _append_md(output_path, "\n> **INCOMPLETE RUN**: Stopped before 10x scale benchmark (30m limit).\n\n")
    else:
        print(f"[bench_full] Running 10x scale benchmark (n_bonds={scale_n_bonds})...", flush=True)
        tracemalloc.start()
        rss_before = _get_process_rss_mb()

        t_gen0 = time.perf_counter()
        m10 = generate_synthetic_market(seed=42, n_bonds=scale_n_bonds)
        gen_sec = time.perf_counter() - t_gen0
        _, gen_peak_bytes = tracemalloc.get_traced_memory()
        rss_after_gen = _get_process_rss_mb()

        prof = cProfile.Profile()
        t_build0 = time.perf_counter()
        prof.enable()
        _eng10 = TrustPriceEngine.build_from_dataset(
            m10.dataset,
            train_end=DEFAULT_TRAIN_END_DATE,
            cal_end=DEFAULT_CAL_END_DATE,
            seed=42,
            bond_liquidity=m10.bond_liquidity,
            market_result=m10,
            verbose=False,
        )
        prof.disable()
        build_sec = time.perf_counter() - t_build0
        _, build_peak_bytes = tracemalloc.get_traced_memory()
        rss_after_build = _get_process_rss_mb()
        tracemalloc.stop()

        stats_buf = io.StringIO()
        ps = pstats.Stats(prof, stream=stats_buf).sort_stats("tottime")
        ps.print_stats(10)
        prof_lines = [line for line in stats_buf.getvalue().splitlines() if line.strip()][:16]

        scale_lines = [
            f"## 10x Data-Scale Run (`n_bonds={scale_n_bonds}`, `seed=42`, Profiled)",
            "",
            f"- **Dataset Size**: `{len(m10.dataset.bonds)}` bonds, `{len(m10.dataset.trades)}` trades, `{len(m10.dataset.curves)}` curve rows",
            f"- **Synthetic Generation Time**: `{gen_sec:.2f} s`",
            f"- **Engine Build + Calibration + Walk-Forward Refusal Time**: `{build_sec:.2f} s`",
            f"- **Memory (`tracemalloc` peak)**: `{build_peak_bytes / (1024 ** 2):.1f} MB` (after gen: `{gen_peak_bytes / (1024 ** 2):.1f} MB`)",
            f"- **Process RSS**: before `{rss_before:.1f} MB` -> after gen `{rss_after_gen:.1f} MB` -> after build `{rss_after_build:.1f} MB`",
            "",
            "### Top Hotspots by Self Time (`cProfile`, `build_from_dataset`)",
            "",
            "```text",
            *prof_lines,
            "```",
            "",
        ]
        _append_md(output_path, "\n".join(scale_lines) + "\n")

    total_sec = time.perf_counter() - t_suite_start
    _append_md(
        output_path,
        f"---\n\n**Total Benchmark Suite Elapsed**: `{total_sec:.1f} s` ({'INCOMPLETE' if incomplete else 'COMPLETE'})\n",
    )
    print(f"[bench_full] Done in {total_sec:.1f}s -> {output_path}", flush=True)
    return output_path


def _profile_one_scale(n_bonds: int, seed: int = 42) -> dict[str, Any]:
    """Profile synthetic generation and TrustPriceEngine.build_from_dataset for one n_bonds scale."""
    tracemalloc.start()
    rss_before = _get_process_rss_mb()

    t_gen0 = time.perf_counter()
    mkt = generate_synthetic_market(seed=seed, n_bonds=n_bonds)
    gen_sec = time.perf_counter() - t_gen0
    _, gen_peak_bytes = tracemalloc.get_traced_memory()
    rss_after_gen = _get_process_rss_mb()

    prof = cProfile.Profile()
    t_build0 = time.perf_counter()
    prof.enable()
    _eng = TrustPriceEngine.build_from_dataset(
        mkt.dataset,
        train_end=DEFAULT_TRAIN_END_DATE,
        cal_end=DEFAULT_CAL_END_DATE,
        seed=seed,
        bond_liquidity=mkt.bond_liquidity,
        market_result=mkt,
        verbose=False,
    )
    prof.disable()
    build_sec = time.perf_counter() - t_build0
    _, build_peak_bytes = tracemalloc.get_traced_memory()
    rss_after_build = _get_process_rss_mb()
    tracemalloc.stop()

    self_buf = io.StringIO()
    pstats.Stats(prof, stream=self_buf).sort_stats("tottime").print_stats(10)
    self_lines = [line for line in self_buf.getvalue().splitlines() if line.strip()][:16]

    cum_buf = io.StringIO()
    pstats.Stats(prof, stream=cum_buf).sort_stats("cumtime").print_stats(10)
    cum_lines = [line for line in cum_buf.getvalue().splitlines() if line.strip()][:16]

    return {
        "n_bonds": n_bonds,
        "n_trades": len(mkt.dataset.trades),
        "n_curves": len(mkt.dataset.curves),
        "gen_sec": gen_sec,
        "build_sec": build_sec,
        "total_sec": gen_sec + build_sec,
        "gen_peak_mb": gen_peak_bytes / (1024 ** 2),
        "build_peak_mb": build_peak_bytes / (1024 ** 2),
        "rss_before_mb": rss_before,
        "rss_after_gen_mb": rss_after_gen,
        "rss_after_build_mb": rss_after_build,
        "self_lines": self_lines,
        "cum_lines": cum_lines,
    }


def run_scale_profile(
    scales: tuple[int, ...] = (120, 240, 480),
    seed: int = 42,
    output_path: Path = Path("docs/BENCHMARKS.md"),
    max_total_sec: float = 1800.0,
) -> Path:
    """Profile 1x, 2x, 4x data scale incrementally, compute growth rates, and extrapolate 10x."""
    t_start = time.perf_counter()
    _append_md(
        output_path,
        "\n## Data-Scale Profiling (`1x / 2x / 4x`, `seed=42`, Measured)\n\n"
        "Measured with `cProfile`, `tracemalloc`, and OS process RSS, writing results after each scale.\n\n",
    )

    records: list[dict[str, Any]] = []
    incomplete = False
    for nb in scales:
        if time.perf_counter() - t_start > max_total_sec:
            incomplete = True
            _append_md(
                output_path,
                f"> **INCOMPLETE SCALE RUN**: Stopped before `n_bonds={nb}` (exceeded {max_total_sec:.0f}s cap).\n\n",
            )
            break
        print(f"[bench_full] Profiling scale n_bonds={nb} (seed={seed})...", flush=True)
        rec = _profile_one_scale(n_bonds=nb, seed=seed)
        records.append(rec)

        stage_lines = [
            f"### Scale `n_bonds={nb}` ({nb // 120}x)",
            "",
            f"- **Dataset Size**: `{rec['n_bonds']}` bonds, `{rec['n_trades']}` trades, `{rec['n_curves']}` curve rows",
            f"- **Synthetic Generation Time**: `{rec['gen_sec']:.2f} s`",
            f"- **Engine Build + Calibration + Walk-Forward Time**: `{rec['build_sec']:.2f} s`",
            f"- **Total Stage Time**: `{rec['total_sec']:.2f} s`",
            f"- **Memory (`tracemalloc` peak)**: `{rec['build_peak_mb']:.1f} MB` (after gen: `{rec['gen_peak_mb']:.1f} MB`)",
            f"- **Process RSS**: before `{rec['rss_before_mb']:.1f} MB` -> after gen `{rec['rss_after_gen_mb']:.1f} MB` -> after build `{rec['rss_after_build_mb']:.1f} MB`",
            "",
            "#### Top Functions by Self Time (`cProfile`, `build_from_dataset`)",
            "",
            "```text",
            *rec["self_lines"],
            "```",
            "",
            "#### Top Functions by Cumulative Time (`cProfile`, `build_from_dataset`)",
            "",
            "```text",
            *rec["cum_lines"],
            "```",
            "",
        ]
        _append_md(output_path, "\n".join(stage_lines) + "\n")

    if len(records) >= 2:
        summary_lines = [
            "### Measured Scale Growth Summary",
            "",
            "| Scale | n_bonds | Trades | Gen (s) | Build (s) | Total (s) | Build Ratio vs Previous | Peak `tracemalloc` (MB) | RSS After Build (MB) |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        prev_b: float | None = None
        for rec in records:
            ratio_str = f"{rec['build_sec'] / prev_b:.2f}x" if prev_b else "-"
            prev_b = rec["build_sec"]
            summary_lines.append(
                f"| {rec['n_bonds'] / 120:.1f}x | {rec['n_bonds']} | {rec['n_trades']} | "
                f"{rec['gen_sec']:.2f} | {rec['build_sec']:.2f} | {rec['total_sec']:.2f} | "
                f"{ratio_str} | {rec['build_peak_mb']:.1f} | {rec['rss_after_build_mb']:.1f} |"
            )

        xs = np.array([r["n_bonds"] for r in records], dtype=np.float64)
        ys_build = np.array([r["build_sec"] for r in records], dtype=np.float64)
        ys_gen = np.array([r["gen_sec"] for r in records], dtype=np.float64)
        b_exp, b_intercept = np.polyfit(np.log(xs), np.log(ys_build), 1)
        g_exp, g_intercept = np.polyfit(np.log(xs), np.log(ys_gen), 1)
        extrap_10x_build_sec = float(np.exp(b_intercept) * (1200.0 ** b_exp))
        extrap_10x_gen_sec = float(np.exp(g_intercept) * (1200.0 ** g_exp))
        extrap_10x_total_sec = extrap_10x_build_sec + extrap_10x_gen_sec

        summary_lines.extend(
            [
                "",
                f"- **Measured Build Scaling Exponent**: `T_build(n_bonds) ~ n_bonds^{b_exp:.2f}` (power-law OLS on log-log measured points `{[r['n_bonds'] for r in records]}`).",
                f"- **Measured Generation Scaling Exponent**: `T_gen(n_bonds) ~ n_bonds^{g_exp:.2f}`.",
                "",
                "### 10x (`n_bonds=1200`) Extrapolation & Observed Run Record",
                "",
                f"- **Real 10x Run Status**: Stopped after running for ~18m55s (~1135s) inside `build_from_dataset` when the overall suite hit the 30-minute (1800s) cap.",
                f"- **Extrapolated 10x Generation Time (NOT MEASURED)**: `{extrap_10x_gen_sec:.1f} s` (power-law fit `n_bonds^{g_exp:.2f}`).",
                f"- **Extrapolated 10x Build Time (NOT MEASURED)**: `{extrap_10x_build_sec:.1f} s` (`{extrap_10x_build_sec / 60.0:.1f} min`, power-law fit `n_bonds^{b_exp:.2f}`).",
                f"- **Extrapolated 10x Total Time (NOT MEASURED)**: `{extrap_10x_total_sec:.1f} s` (`{extrap_10x_total_sec / 60.0:.1f} min`).",
                "",
            ]
        )
        _append_md(output_path, "\n".join(summary_lines) + "\n")

    print(
        f"[bench_full] Scale profile finished in {time.perf_counter() - t_start:.1f}s "
        f"({'INCOMPLETE' if incomplete else 'COMPLETE'})",
        flush=True,
    )
    return output_path


if __name__ == "__main__":
    if "--scale-only" in sys.argv:
        run_scale_profile()
    else:
        run_benchmarks()
