"""Command-line interface for TrustPrice batch and custom-CSV valuation."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

from trustprice.api.passport import ensure_finite_json, sanitize_csv_cell
from trustprice.api.service import MAX_BATCH_BYTES, MAX_BATCH_ROWS, TrustPriceEngine
from trustprice.data import validate_and_load_csv


def _write_batch_output(
    passports: list,
    errors: list,
    output_path: Path,
    fmt: str,
    is_synthetic: bool,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        payload = ensure_finite_json(
            {
                "is_synthetic_data": is_synthetic,
                "processed_count": len(passports),
                "error_count": len(errors),
                "passports": [p.model_dump(mode="json") for p in passports],
                "errors": [
                    {"row_number": e.row_number, "field": e.field, "reason": e.reason}
                    for e in errors
                ],
            }
        )
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    else:
        fieldnames = [
            "bond_id",
            "as_of_date",
            "method",
            "interval_level",
            "is_synthetic_data",
            "point_spread_bps",
            "point_clean_price",
            "price_status",
            "decision",
            "reason_codes",
            "plain_reason",
        ]
        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for p in passports:
                writer.writerow(
                    {
                        "bond_id": sanitize_csv_cell(p.bond_id),
                        "as_of_date": sanitize_csv_cell(p.as_of_date.isoformat()),
                        "method": sanitize_csv_cell(p.method),
                        "interval_level": sanitize_csv_cell(p.interval_level),
                        "is_synthetic_data": sanitize_csv_cell(p.is_synthetic_data),
                        "point_spread_bps": sanitize_csv_cell(p.point_spread_bps),
                        "point_clean_price": sanitize_csv_cell(p.point_clean_price),
                        "price_status": sanitize_csv_cell(p.price_status),
                        "decision": sanitize_csv_cell(p.decision),
                        "reason_codes": sanitize_csv_cell(";".join(p.reason_codes)),
                        "plain_reason": sanitize_csv_cell(p.plain_reason),
                    }
                )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TrustPrice valuation CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    batch_p = subparsers.add_parser("batch", help="Valuate a batch CSV using the default synthetic engine")
    batch_p.add_argument("--input", required=True, type=Path, help="Input CSV file path")
    batch_p.add_argument("--output", required=True, type=Path, help="Output file path (.json or .csv)")
    batch_p.add_argument("--format", choices=("json", "csv"), default="json")
    batch_p.add_argument("--seed", type=int, default=42)

    eval_p = subparsers.add_parser(
        "evaluate-csv",
        help="Train & calibrate on user-supplied CSVs, then valuate a batch CSV",
    )
    eval_p.add_argument("--bonds", required=True, type=Path)
    eval_p.add_argument("--trades", required=True, type=Path)
    eval_p.add_argument("--curves", required=True, type=Path)
    eval_p.add_argument("--rating-events", type=Path, default=None)
    eval_p.add_argument("--batch", required=True, type=Path)
    eval_p.add_argument("--output", required=True, type=Path)
    eval_p.add_argument("--format", choices=("json", "csv"), default="json")
    eval_p.add_argument("--train-end", type=str, default=None)
    eval_p.add_argument("--cal-end", type=str, default=None)
    eval_p.add_argument("--seed", type=int, default=42)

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
        _write_batch_output(passports, errors, args.output, args.format, engine.is_synthetic)
        print(f"Processed {len(passports)} bond(s), {len(errors)} error(s) -> {args.output}")
        return 0 if len(passports) > 0 or len(errors) == 0 else 1

    if args.command == "evaluate-csv":
        for p in (args.bonds, args.trades, args.curves, args.batch):
            if not p.is_file():
                print(f"Input file not found: {p}", file=sys.stderr)
                return 1
        if args.batch.stat().st_size > MAX_BATCH_BYTES:
            print(f"Batch CSV exceeds {MAX_BATCH_BYTES} bytes limit", file=sys.stderr)
            return 1

        dataset, load_errors = validate_and_load_csv(
            args.bonds,
            args.trades,
            args.curves,
            args.rating_events,
            strict=True,
            is_synthetic=False,
        )
        if load_errors:
            print(f"Dataset validation errors: {load_errors}", file=sys.stderr)
            return 1

        t_end = date.fromisoformat(args.train_end) if args.train_end else None
        c_end = date.fromisoformat(args.cal_end) if args.cal_end else None
        engine = TrustPriceEngine.build_from_dataset(
            dataset, train_end=t_end, cal_end=c_end, seed=args.seed, verbose=True
        )
        csv_text = args.batch.read_text(encoding="utf-8")
        passports, errors = engine.evaluate_batch_csv(csv_text, max_rows=MAX_BATCH_ROWS)
        _write_batch_output(passports, errors, args.output, args.format, engine.is_synthetic)
        print(f"Processed {len(passports)} bond(s), {len(errors)} error(s) -> {args.output}")
        return 0 if len(passports) > 0 or len(errors) == 0 else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
