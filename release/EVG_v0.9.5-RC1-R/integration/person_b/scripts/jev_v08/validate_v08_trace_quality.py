
"""Cross-file quality checks for QNX v0.8 JEV traces."""

import argparse
from dataclasses import dataclass, field
from pathlib import Path
try:
    # Used when running the validator directly.
    from parse_v08_traces import (
        DEFAULT_FIXTURE_DIR,
        parse_release_csv,
        parse_steps_csv,
    )
except ModuleNotFoundError:
    # Used when pytest imports the validator as a module.
    from scripts.jev_v08.parse_v08_traces import (
        DEFAULT_FIXTURE_DIR,
        parse_release_csv,
        parse_steps_csv,
    )


@dataclass
class QualityReport:
    """Stores the results of cross-file trace checks."""

    issues: list[str] = field(default_factory=list)

    @property
    def passed(self):
        return not self.issues


def validate_trace_pair(release_trace, steps_trace):
    """Check relationships between release records and plant-step attempts."""

    report = QualityReport()

    # Group plant-step attempts by their release slot.
    steps_by_slot = {}
    for step in steps_trace.rows:
        slot = int(step["slot"])
        steps_by_slot.setdefault(slot, []).append(step)

    releases_by_slot = {
        int(row["slot"]): row for row in release_trace.rows
    }

    release_slots = set(releases_by_slot)
    step_slots = set(steps_by_slot)

    # Every plant-step attempt must belong to a recorded release.
    for slot in sorted(step_slots - release_slots):
        report.issues.append(
            f"Step records exist for missing release slot {slot}"
        )

    previous_release = None

    for slot, release in releases_by_slot.items():
        attempts = steps_by_slot.get(slot, [])

        # Check that substeps start at zero and increase without gaps.
        substeps = [int(step["sub"]) for step in attempts]
        expected_substeps = list(range(len(attempts)))

        if substeps != expected_substeps:
            report.issues.append(
                f"Slot {slot}: substep order is {substeps}, "
                f"expected {expected_substeps}"
            )

        successful_steps = 0

        # Check each attempt's tick progression.
        for index, step in enumerate(attempts):
            tick_before = int(step["tick_before"])
            tick_after = int(step["tick_after"])
            tick_change = tick_after - tick_before

            if tick_change == 1:
                successful_steps += 1
            elif tick_change != 0:
                report.issues.append(
                    f"Slot {slot}, substep {step['sub']}: "
                    f"tick changed by {tick_change}, expected 0 or 1"
                )

            # Consecutive attempts should connect their tick counters.
            if index > 0:
                previous_tick = int(attempts[index - 1]["tick_after"])
                if tick_before != previous_tick:
                    report.issues.append(
                        f"Slot {slot}, substep {step['sub']}: "
                        "tick_before does not match previous tick_after"
                    )

        # The release record reports completed simulation steps.
        recorded_steps = int(release["steps"])
        if recorded_steps != successful_steps:
            report.issues.append(
                f"Slot {slot}: release.steps={recorded_steps}, "
                f"but {successful_steps} successful steps were observed"
            )

        # Compare release-level tick progression with step-level results.
        release_tick_change = (
            int(release["tick_after"]) - int(release["tick_before"])
        )

        if release_tick_change != successful_steps:
            report.issues.append(
                f"Slot {slot}: release tick change={release_tick_change}, "
                f"but {successful_steps} successful steps were observed"
            )

        # When attempts exist, their first and last ticks should match
        # the release-level tick boundaries.
        if attempts:
            first_tick = int(attempts[0]["tick_before"])
            last_tick = int(attempts[-1]["tick_after"])

            if first_tick != int(release["tick_before"]):
                report.issues.append(
                    f"Slot {slot}: first step tick_before does not match "
                    "release.tick_before"
                )

            if last_tick != int(release["tick_after"]):
                report.issues.append(
                    f"Slot {slot}: last step tick_after does not match "
                    "release.tick_after"
                )

        # Check slot gaps against the cumulative skipped counter.
        if previous_release is not None:
            previous_slot = int(previous_release["slot"])
            previous_skipped = int(previous_release["skipped"])
            current_skipped = int(release["skipped"])

            missing_slots = slot - previous_slot - 1
            skipped_increase = current_skipped - previous_skipped

            if skipped_increase != missing_slots:
                report.issues.append(
                    f"Slot {slot}: skipped counter increased by "
                    f"{skipped_increase}, but {missing_slots} slots "
                    "are missing since the previous release"
                )

        previous_release = release

    return report


def main():
    parser = argparse.ArgumentParser(
        description="Validate relationships between QNX v0.8 traces."
    )
    parser.add_argument(
        "--scenario",
        default="nominal_r01",
        choices=[
            "nominal_r01",
            "advice_valid_r01",
            "advice_expire_dispatch_r01",
            "partial_fault_r01",
        ],
    )
    parser.add_argument(
        "--fixture-dir",
        default=DEFAULT_FIXTURE_DIR,
    )

    args = parser.parse_args()

    fixture_dir = Path(args.fixture_dir)

    release_path = fixture_dir / f"{args.scenario}_release.csv"
    steps_path = fixture_dir / f"{args.scenario}_steps.csv"

    release = parse_release_csv(release_path)
    steps = parse_steps_csv(steps_path)

    if release.has_errors or steps.has_errors:
        print("Structural parsing errors found. Quality checks stopped.")
        raise SystemExit(1)

    report = validate_trace_pair(release, steps)

    print(f"\nJEV v0.8 DATA-QUALITY REPORT: {args.scenario}")
    print("=" * 60)

    if report.passed:
        print("CROSS-FILE QUALITY CHECK: PASS")
    else:
        print(f"Issues found: {len(report.issues)}")
        for issue in report.issues:
            print(f"- {issue}")
        print("\nCROSS-FILE QUALITY CHECK: REVIEW REQUIRED")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
