"""Compare the frozen A2 optimizer and Person B's faster candidate on A2 logs.

Run from the EVG_v0.9.5-A2 package root:
    python scripts/person_b_v095/benchmark_optimizer_a2.py --repeats 3 --warmups 3

This measures optimizer-call time only. It is not the full Supervisor.decide()
time and is not QNX/WCET evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import statistics
import sys
from dataclasses import replace
from pathlib import Path
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / "integration"
PERSON_B = INTEGRATION / "person_b"
for path in (ROOT, INTEGRATION, PERSON_B):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from shared_model import DRIVE, LIMITS, MOTORS, V, battery_for, optimize as reference_optimize
from scripts.jev_v09.motor_loss import MotorLossModel
from integration.jev_v095_b.optimizer import FastTorqueSplitOptimizer

DEFAULT_LOGS = (
    ROOT.parent / "target_evidence_A2" / "qnx_v095a2_hrt_adaptation_001.jsonl",
    ROOT.parent / "target_evidence_A2" / "qnx_v095a2_hrt_60s_001.jsonl",
)


def load_rows(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"no records found in {path}")
    return rows


def fast_optimize(observation: dict, grid: int = 200, coefficients=None):
    """Use exactly the A2 shared configuration with the faster optimizer."""
    battery, _ = battery_for(observation["soc"], observation["temp"])
    if coefficients is None:
        motors = MOTORS
    else:
        if len(coefficients) != 2:
            raise ValueError("two motor coefficients required")
        motors = [
            MotorLossModel(replace(model.parameters, a_w_per_nm2=float(value)))
            for model, value in zip(MOTORS, coefficients)
        ]
    optimizer = FastTorqueSplitOptimizer(*motors, *LIMITS, DRIVE, grid, battery)
    result = optimizer.optimize(
        observation["demand"],
        observation["wf"],
        observation["wr"],
        V[40],
        battery_soc=observation["soc"],
        battery_temperature_c=observation["temp"],
    )
    if result.best_candidate is None:
        return 2, 0.5, None
    return 1, result.best_candidate.beta, result.best_candidate.battery_chemical_power_w


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    # Nearest-rank percentile.
    rank = max(1, int((p / 100.0) * len(ordered) + 0.999999))
    return ordered[min(rank - 1, len(ordered) - 1)]


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "n": len(values),
        "mean_ms": statistics.fmean(values),
        "median_ms": statistics.median(values),
        "p95_ms": percentile(values, 95),
        "p99_ms": percentile(values, 99),
        "max_ms": max(values),
    }


def make_workloads(logs: list[Path], limit_per_log: int):
    workloads = []
    for path in logs:
        rows = load_rows(path)
        if limit_per_log > 0:
            rows = rows[:limit_per_log]
        for mode in ("nominal", "adaptive_effective"):
            cases = []
            for index, row in enumerate(rows):
                adaptive = row.get("adaptive") or {}
                coefficients = None if mode == "nominal" else adaptive.get("effective_coefficients")
                if mode == "adaptive_effective":
                    if not (isinstance(coefficients, list) and len(coefficients) == 2):
                        continue
                    nominal = [model.parameters.a_w_per_nm2 for model in MOTORS]
                    if all(float(value) == nominal_value
                           for value, nominal_value in zip(coefficients, nominal)):
                        # No adaptive change for this row; testing it again would
                        # be an identical nominal-coefficient call.
                        continue
                # The optimizer sees current observations only. Recorded beta and
                # future rows are deliberately not passed to either implementation.
                cases.append((index, row, coefficients))
            if cases:
                workloads.append((path.name, mode, cases))
    return workloads


def main() -> int:
    parser = argparse.ArgumentParser(description="A2 recorded-input optimizer A/B benchmark")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--warmups", type=int, default=3)
    parser.add_argument("--limit-per-log", type=int, default=0,
                        help="optional quick smoke limit; 0 means use every row")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "person_b_v095")
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("use at least three measured repetitions")
    if args.warmups < 1:
        parser.error("use at least one warm-up")
    if args.limit_per_log < 0:
        parser.error("--limit-per-log cannot be negative")

    logs = list(DEFAULT_LOGS)
    missing = [path for path in logs if not path.is_file()]
    if missing:
        parser.error(
            "A2 test logs not found. Extract QNX_test_data.zip beside the A2 source "
            "so target_evidence_A2 is a sibling of EVG_v0.9.5-A2. Missing: "
            + ", ".join(str(path) for path in missing)
        )

    workloads = make_workloads(logs, args.limit_per_log)
    all_rows = [(name, mode, index, row, coeff)
                for name, mode, cases in workloads
                for index, row, coeff in cases]
    if not all_rows:
        parser.error("no optimizer test rows were selected")

    # Correctness sweep first; no timing and no use of logged beta as an input.
    parity_failures = []
    for log_name, mode, index, row, coefficients in all_rows:
        expected = reference_optimize(row, grid=200, coefficients=coefficients)
        actual = fast_optimize(row, grid=200, coefficients=coefficients)
        if expected[0] != actual[0]:
            parity_failures.append((log_name, mode, index, "status", expected[0], actual[0]))
            continue
        if expected[0] == 1:
            beta_error = abs(expected[1] - actual[1])
            objective_error = abs(expected[2] - actual[2])
            objective_tolerance = max(0.1, 1e-6 * abs(expected[2]))
            if beta_error > 1e-12 or objective_error > objective_tolerance:
                parity_failures.append((log_name, mode, index, "value",
                                        beta_error, objective_error, objective_tolerance))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = args.output_dir / "optimizer_benchmark_a2_rows.csv"
    summary_path = args.output_dir / "optimizer_benchmark_a2_summary.csv"

    timing_rows = []
    # Warm each implementation on a small prefix of each workload.
    for _, _, cases in workloads:
        for _, row, coefficients in cases[:args.warmups]:
            for _ in range(args.warmups):
                reference_optimize(row, grid=200, coefficients=coefficients)
                fast_optimize(row, grid=200, coefficients=coefficients)

    # Run sequentially, never concurrently. Alternate which implementation goes
    # first on each repeat to reduce systematic order/thermal bias.
    for repeat in range(1, args.repeats + 1):
        versions = ("reference", "fast") if repeat % 2 else ("fast", "reference")
        for version in versions:
            for log_name, mode, cases in workloads:
                for index, row, coefficients in cases:
                    start = perf_counter_ns()
                    if version == "reference":
                        result = reference_optimize(row, grid=200, coefficients=coefficients)
                    else:
                        result = fast_optimize(row, grid=200, coefficients=coefficients)
                    elapsed_ms = (perf_counter_ns() - start) / 1_000_000.0
                    timing_rows.append({
                        "log": log_name,
                        "mode": mode,
                        "row_index": index,
                        "repeat": repeat,
                        "implementation": version,
                        "elapsed_ms": elapsed_ms,
                        "status": result[0],
                        "beta": result[1],
                        "objective_w": result[2],
                    })

    with raw_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(timing_rows[0]))
        writer.writeheader()
        writer.writerows(timing_rows)

    summary_rows = []
    keys = sorted({(r["log"], r["mode"], r["implementation"]) for r in timing_rows})
    for log_name, mode, implementation in keys:
        values = [r["elapsed_ms"] for r in timing_rows
                  if (r["log"], r["mode"], r["implementation"]) == (log_name, mode, implementation)]
        summary_rows.append({
            "log": log_name,
            "mode": mode,
            "implementation": implementation,
            **summarize(values),
        })

    with summary_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)

    print("A2 optimizer benchmark")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {platform.platform()}")
    print(f"Rows per workload: {[len(cases) for _, _, cases in workloads]}")
    print("Adaptive-effective rows with coefficients identical to nominal are skipped as duplicates.")
    print(f"Measured repeats: {args.repeats}; warmups: {args.warmups}")
    print(f"Parity failures: {len(parity_failures)}")
    for failure in parity_failures[:10]:
        print("PARITY FAILURE:", failure)
    for row in summary_rows:
        print(
            f"{row['log']} | {row['mode']} | {row['implementation']}: "
            f"mean={row['mean_ms']:.3f} ms, median={row['median_ms']:.3f} ms, "
            f"p95={row['p95_ms']:.3f} ms, p99={row['p99_ms']:.3f} ms, "
            f"max={row['max_ms']:.3f} ms (n={row['n']})"
        )
    print(f"Raw timings: {raw_path}")
    print(f"Summary: {summary_path}")
    print("Optimizer-call timing only; not full advisor time or QNX/WCET evidence.")
    return 1 if parity_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
