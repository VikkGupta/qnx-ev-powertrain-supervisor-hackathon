"""Host-side benchmark for the v0.9 bounded torque-split search.

Run from the repository root:
    python -m scripts.jev_v09.benchmark_torque_split_optimizer --repeats 5

These measurements describe this host/Python environment only. They are not
QNX target timings, worst-case execution-time evidence, or safety guarantees.
"""

from __future__ import annotations

import argparse
import platform
import statistics
import sys
from time import perf_counter_ns

from scripts.jev_v09.motor_loss import MotorLossModel, MotorLossParameters
from scripts.jev_v09.torque_split_optimizer import (
    MAX_GRID_INTERVALS,
    MotorOperatingLimits,
    TorqueSplitOptimizer,
)


def build_optimizer(grid_intervals: int) -> TorqueSplitOptimizer:
    """Build a reproducible synthetic benchmark instance."""
    front = MotorLossModel(
        MotorLossParameters(
            a_w_per_nm2=0.12,
            b_w_per_rad_s=1.5,
            c_w_per_rad_s2=0.02,
            d_w=8.0,
            parameter_set_id="synthetic_benchmark_front_v1",
            provenance="synthetic host benchmark; not measured or calibrated",
        )
    )
    rear = MotorLossModel(
        MotorLossParameters(
            a_w_per_nm2=0.065,
            b_w_per_rad_s=1.5,
            c_w_per_rad_s2=0.02,
            d_w=8.0,
            parameter_set_id="synthetic_benchmark_rear_v1",
            provenance="synthetic host benchmark; not measured or calibrated",
        )
    )
    limits = MotorOperatingLimits(
        max_motoring_torque_nm=1000.0,
        max_regen_torque_nm=1000.0,
        max_angular_speed_rad_s=2000.0,
    )
    return TorqueSplitOptimizer(
        front_motor=front,
        rear_motor=rear,
        front_limits=limits,
        rear_limits=limits,
        grid_intervals=grid_intervals,
    )


def benchmark_one(grid_intervals: int, repeats: int, warmups: int) -> tuple[float, float, float, int]:
    optimizer = build_optimizer(grid_intervals)
    for _ in range(warmups):
        optimizer.optimize(300.0, 100.0, 100.0, auxiliary_power_w=1500.0)

    durations_ms = []
    candidate_count = grid_intervals + 1
    for _ in range(repeats):
        start = perf_counter_ns()
        result = optimizer.optimize(300.0, 100.0, 100.0, auxiliary_power_w=1500.0)
        elapsed_ms = (perf_counter_ns() - start) / 1_000_000.0
        if result.best_candidate is None:
            raise RuntimeError(f"benchmark case unexpectedly infeasible: {grid_intervals}")
        durations_ms.append(elapsed_ms)
        candidate_count = result.candidate_count

    return (
        statistics.median(durations_ms),
        min(durations_ms),
        max(durations_ms),
        candidate_count,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark bounded v0.9 torque-split optimisation.")
    parser.add_argument(
        "--grid-intervals",
        nargs="+",
        type=int,
        default=[100, 1000, 10000, 100000],
        help="Grid interval counts to measure (default: 100 1000 10000 100000).",
    )
    parser.add_argument("--repeats", type=int, default=5, help="Measured runs per size (default: 5).")
    parser.add_argument("--warmups", type=int, default=1, help="Unmeasured warm-up runs (default: 1).")
    args = parser.parse_args()

    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    if args.warmups < 0:
        parser.error("--warmups cannot be negative")
    if not args.grid_intervals:
        parser.error("provide at least one grid interval count")
    for count in args.grid_intervals:
        if not 1 <= count <= MAX_GRID_INTERVALS:
            parser.error(f"grid intervals must be between 1 and {MAX_GRID_INTERVALS}: {count}")

    print("v0.9 TORQUE-SPLIT OPTIMISER — HOST BENCHMARK")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {platform.platform()}")
    print(f"Repeats: {args.repeats}; warm-ups: {args.warmups}")
    print("Parameters: synthetic, fixed operating point (D=300 Nm; both speeds=100 rad/s)")
    print("This is not QNX target timing or worst-case execution-time evidence.\n")
    print(f"{'Intervals':>12} {'Candidates':>12} {'Median ms':>12} {'Min ms':>12} {'Max ms':>12} {'us/candidate':>15}")

    for count in args.grid_intervals:
        median_ms, minimum_ms, maximum_ms, candidates = benchmark_one(
            count, args.repeats, args.warmups
        )
        microseconds_per_candidate = median_ms * 1000.0 / candidates
        print(
            f"{count:12d} {candidates:12d} {median_ms:12.3f} "
            f"{minimum_ms:12.3f} {maximum_ms:12.3f} {microseconds_per_candidate:15.4f}"
        )

    print("\nComplexity: O(N) candidate evaluations and O(1) candidate-storage memory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
