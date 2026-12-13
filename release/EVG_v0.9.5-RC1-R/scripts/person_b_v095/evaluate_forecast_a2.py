"""Causal evaluation of the existing A2 persistence and trend forecasts.

Forecasts are read from each recorded row's adaptive.forecast field. A forecast
issued at model_ns=t is scored only against the observed demand at the exact
future timestamp t + horizon. No interpolation or future value is used to
construct a forecast.

Run from the A2 package root:
    python scripts/person_b_v095/evaluate_forecast_a2.py
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / "integration"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(INTEGRATION) not in sys.path:
    sys.path.insert(0, str(INTEGRATION))

from adaptive_jev.predictor import HORIZONS, Predictor  # noqa: E402

METHODS = ("persistence", "trend")
NS_PER_MS = 1_000_000
DEFAULT_LOGS = (
    ROOT.parent / "target_evidence_A2" / "qnx_v095a2_hrt_adaptation_001.jsonl",
    ROOT.parent / "target_evidence_A2" / "qnx_v095a2_hrt_60s_001.jsonl",
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: row must be a JSON object")
            rows.append(row)
    if not rows:
        raise ValueError(f"{path}: no records")
    return rows


def load_rate_limit(config_path: Path) -> float:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    value = float(config["demand_rate_limit_nm_s"])
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("demand_rate_limit_nm_s must be finite and positive")
    return value


def verify_logged_forecasts(rows: list[dict[str, Any]], rate_limit: float, *, tolerance: float = 1e-9) -> int:
    """Replay predictor chronologically from current/past demand and verify log values."""
    predictor = Predictor(rate_limit=rate_limit)
    checked = 0
    previous_time: int | None = None
    for index, row in enumerate(rows):
        model_ns = int(row["model_ns"])
        demand = float(row["demand"])
        if not math.isfinite(demand):
            raise ValueError(f"row {index}: demand is not finite")
        if previous_time is not None and model_ns <= previous_time:
            raise ValueError(f"row {index}: model_ns must be strictly increasing")
        previous_time = model_ns

        expected = predictor.update(model_ns, demand)
        logged = (row.get("adaptive") or {}).get("forecast")
        if not isinstance(logged, dict):
            raise ValueError(f"row {index}: adaptive.forecast is missing")
        for horizon in HORIZONS:
            logged_horizon = logged.get(str(horizon))
            if not isinstance(logged_horizon, dict):
                raise ValueError(f"row {index}: forecast horizon {horizon} is missing")
            for method in METHODS:
                value = logged_horizon.get(method)
                if value is None or not math.isfinite(float(value)):
                    raise ValueError(f"row {index}: {method} forecast at {horizon} ms is invalid")
                if not math.isclose(float(value), float(expected[str(horizon)][method]),
                                    rel_tol=0.0, abs_tol=tolerance):
                    raise ValueError(
                        f"row {index}: logged {method}/{horizon} forecast differs from causal replay"
                    )
                checked += 1
    return checked


def evaluate_log(path: Path, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_time: dict[int, dict[str, Any]] = {}
    times: list[int] = []
    for index, row in enumerate(rows):
        timestamp = int(row["model_ns"])
        if timestamp in by_time:
            raise ValueError(f"{path.name}: duplicate model_ns {timestamp}")
        by_time[timestamp] = row
        times.append(timestamp)
    if times != sorted(times):
        raise ValueError(f"{path.name}: observations are not time ordered")

    scored: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    for horizon in HORIZONS:
        for method in METHODS:
            errors: list[float] = []
            signed_errors: list[float] = []
            unmatched_future = 0
            missing_forecast = 0
            for row in rows:
                issue_ns = int(row["model_ns"])
                target_ns = issue_ns + int(horizon) * NS_PER_MS
                target = by_time.get(target_ns)
                if target is None:
                    unmatched_future += 1
                    continue
                forecast_map = (row.get("adaptive") or {}).get("forecast") or {}
                horizon_forecast = forecast_map.get(str(horizon)) or {}
                prediction = horizon_forecast.get(method)
                if prediction is None:
                    missing_forecast += 1
                    continue
                predicted_nm = float(prediction)
                actual_nm = float(target["demand"])
                if not math.isfinite(predicted_nm) or not math.isfinite(actual_nm):
                    missing_forecast += 1
                    continue
                signed_error = predicted_nm - actual_nm
                absolute_error = abs(signed_error)
                errors.append(absolute_error)
                signed_errors.append(signed_error)
                scored.append({
                    "log": path.name,
                    "issue_model_ns": issue_ns,
                    "target_model_ns": target_ns,
                    "horizon_ms": horizon,
                    "method": method,
                    "predicted_demand_nm": predicted_nm,
                    "actual_demand_nm": actual_nm,
                    "signed_error_nm": signed_error,
                    "absolute_error_nm": absolute_error,
                })
            if not errors:
                raise ValueError(f"{path.name}: no matched forecasts for {method}/{horizon} ms")
            summaries.append({
                "scope": "per_log",
                "log": path.name,
                "method": method,
                "horizon_ms": horizon,
                "matched": len(errors),
                "unmatched_future": unmatched_future,
                "missing_forecast": missing_forecast,
                "mae_nm": statistics.fmean(errors),
                "rmse_nm": math.sqrt(statistics.fmean(value * value for value in signed_errors)),
                "bias_nm": statistics.fmean(signed_errors),
            })
    return summaries, scored


def pooled_summary(scored_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in scored_rows:
        grouped[(int(row["horizon_ms"]), str(row["method"]))].append(row)
    result = []
    for (horizon, method), rows in sorted(grouped.items()):
        absolute = [float(row["absolute_error_nm"]) for row in rows]
        signed = [float(row["signed_error_nm"]) for row in rows]
        result.append({
            "scope": "pooled",
            "log": "both_supplied_logs",
            "method": method,
            "horizon_ms": horizon,
            "matched": len(rows),
            "unmatched_future": "see_per_log_rows",
            "missing_forecast": 0,
            "mae_nm": statistics.fmean(absolute),
            "rmse_nm": math.sqrt(statistics.fmean(value * value for value in signed)),
            "bias_nm": statistics.fmean(signed),
        })
    return result


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        raise ValueError(f"refusing to write empty CSV: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate A2 causal torque-demand forecasts")
    parser.add_argument("--logs", nargs="*", type=Path, default=list(DEFAULT_LOGS))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "person_b_v095")
    args = parser.parse_args()

    config_path = ROOT / "config" / "estimator_config.json"
    rate_limit = load_rate_limit(config_path)
    all_summaries: list[dict[str, Any]] = []
    all_scored: list[dict[str, Any]] = []
    total_replay_checks = 0

    for log_path in args.logs:
        if not log_path.is_file():
            parser.error(f"forecast log not found: {log_path}")
        rows = load_jsonl(log_path)
        total_replay_checks += verify_logged_forecasts(rows, rate_limit)
        summaries, scored = evaluate_log(log_path, rows)
        all_summaries.extend(summaries)
        all_scored.extend(scored)
        gaps_ms = [
            (int(right["model_ns"]) - int(left["model_ns"])) / NS_PER_MS
            for left, right in zip(rows, rows[1:])
        ]
        print(
            f"{log_path.name}: {len(rows)} rows; "
            f"sample intervals (ms)={sorted(set(gaps_ms))}; "
            f"causal forecast replay checks={len(rows) * len(HORIZONS) * len(METHODS)}"
        )

    pooled = pooled_summary(all_scored)
    output = args.output_dir
    write_csv(output / "forecast_metrics_a2.csv", all_summaries + pooled)
    write_csv(output / "forecast_scored_rows_a2.csv", all_scored)

    print(f"Causal replay checks passed: {total_replay_checks}")
    print("\nPooled forecast MAE (Nm):")
    print("horizon_ms,method,matched,mae_nm,rmse_nm,bias_nm")
    for row in pooled:
        print(
            f"{row['horizon_ms']},{row['method']},{row['matched']},"
            f"{row['mae_nm']:.6f},{row['rmse_nm']:.6f},{row['bias_nm']:.6f}"
        )
    print(f"Metrics: {output / 'forecast_metrics_a2.csv'}")
    print(f"Scored rows: {output / 'forecast_scored_rows_a2.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
