"""Command-line interface for TrustPrice batch CSV valuation."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from trustprice.api.passport import ensure_finite_json, sanitize_csv_cell
from trustprice.api.service import MAX_BATCH_BYTES, MAX_BATCH_ROWS, TrustPriceEngine


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TrustPrice batch valuation CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    batch_p = subparsers.add_parser("batch", help="Valuate a batch CSV of bonds")
    batch_p.add_argument("--input", required=True, type=Path, help="Input CSV file path")
    batch_p.add_argument("--output", required=True, type=Path, help="Output file path (.json or .csv)")
    batch_p.add_argument("--format", choices=("json", "csv"), default="json")
    batch_p.add_argument("--seed", type=int, default=42)

    args = parser.parse_args(argv)
    if args.command == "batch":
        if not args.input.is_file():
            print(f"Input file not found: {args.input}", file=sys.stderr)
            return 1
        if args.input.stat().st_size > MAX_BATCH_BYTES:
            print(f"Input CSV exceeds {MAX_BATCH_BYTES} bytes limit", file=sys.stderr)
            return 1

        csv_text = args.input.read_text(encoding="utf-8")
        engine = TrustPriceEngine.load_or_build(seed=args.seed)
        passports, errors = engine.evaluate_batch_csv(csv_text, max_rows=MAX_BATCH_ROWS)

        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.format == "json":
            payload = ensure_finite_json(
                {
                    "processed_count": len(passports),
                    "error_count": len(errors),
                    "passports": [p.model_dump(mode="json") for p in passports],
                    "errors": [
                        {"row_number": e.row_number, "field": e.field, "reason": e.reason}
                        for e in errors
                    ],
                }
            )
            args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        else:
            fieldnames = [
                "bond_id",
                "as_of_date",
                "method",
                "interval_level",
                "point_spread_bps",
                "point_clean_price",
                "price_status",
                "decision",
                "reason_codes",
                "plain_reason",
            ]
            with args.output.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for p in passports:
                    writer.writerow(
                        {
                            "bond_id": sanitize_csv_cell(p.bond_id),
                            "as_of_date": sanitize_csv_cell(p.as_of_date.isoformat()),
                            "method": sanitize_csv_cell(p.method),
                            "interval_level": sanitize_csv_cell(p.interval_level),
                            "point_spread_bps": sanitize_csv_cell(p.point_spread_bps),
                            "point_clean_price": sanitize_csv_cell(p.point_clean_price),
                            "price_status": sanitize_csv_cell(p.price_status),
                            "decision": sanitize_csv_cell(p.decision),
                            "reason_codes": sanitize_csv_cell(";".join(p.reason_codes)),
                            "plain_reason": sanitize_csv_cell(p.plain_reason),
                        }
                    )

        print(f"Processed {len(passports)} bond(s), {len(errors)} error(s) -> {args.output}")
        return 0 if len(passports) > 0 or len(errors) == 0 else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
