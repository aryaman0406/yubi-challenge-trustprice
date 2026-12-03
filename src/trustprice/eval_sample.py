"""End-to-end sample evaluation and startup artifact builder (SYNTHETIC DATA, seed=42)."""

from __future__ import annotations

import sys
import time

from trustprice.api.service import TrustPriceEngine


def main() -> int:
    """Run end-to-end seed=42 pipeline, print metrics, and save startup artifact."""
    seed = 42
    t0 = time.perf_counter()
    print(f"[TrustPrice] Running end-to-end sample evaluation (SYNTHETIC DATA, seed={seed})...")

    engine = TrustPriceEngine.build_from_seed(seed=seed)
    artifact_path = engine.save_artifact()

    rep = engine.uncertainty_report
    if rep.obs_metrics.empty or rep.truth_metrics.empty:
        print("[TrustPrice] ERROR: Empty evaluation metrics", file=sys.stderr)
        return 1

    print(
        f"[TrustPrice] Artifact saved to {artifact_path} "
        f"(code={engine.code_version_hash}, model={engine.model_hash}, data={engine.data_hash})"
    )
    print(f"[TrustPrice] Staleness coef c={rep.staleness_coef:.4f}, aci_as_of={engine.aci_state_as_of_date}")
    print("[TrustPrice] Observed Test Coverage (overall):")
    ov = rep.obs_metrics[rep.obs_metrics["group"] == "overall"]
    print(ov.to_string(index=False))
    print(f"[TrustPrice] Sample evaluation complete in {time.perf_counter() - t0:.2f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
