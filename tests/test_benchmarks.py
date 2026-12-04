"""Fast smoke test for the full benchmark suite on a tiny market."""

from __future__ import annotations

from pathlib import Path

from trustprice.bench_full import run_benchmarks


def test_bench_full_smoke_tiny_market(tmp_path: Path) -> None:
    """Verify bench_full executes end-to-end on a tiny market without altering CI budget."""
    out = tmp_path / "BENCHMARKS.md"
    result = run_benchmarks(
        seeds=(1001,),
        n_bonds=10,
        scale_n_bonds=10,
        output_path=out,
        max_total_sec=300.0,
        n_warmup=2,
        n_latency=5,
        n_batch=10,
        run_http=True,
        latency_seed=1001,
    )
    assert result == out
    text = out.read_text(encoding="utf-8")
    assert "### Seed 1001" in text
    assert "## 1-Seed Summary" in text
    assert "## Latency & Throughput" in text
    assert "## 10x Data-Scale Run" in text
    assert "COMPLETE" in text
