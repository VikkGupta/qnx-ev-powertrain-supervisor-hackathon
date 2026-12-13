
import argparse
import csv
from dataclasses import dataclass, field
from pathlib import Path


# Find the repository root.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Default location of Person A's reference fixtures.
DEFAULT_FIXTURE_DIR = (
    PROJECT_ROOT
    / "runtime"
    / "EVG_QNX_RT_Application_v0.8"
    / "docs"
    / "jev_fixtures"
)

# Original release fields. Newer versions may contain extra fields.
REQUIRED_RELEASE_FIELDS = [
    "slot", "batch", "skipped", "skipped_after",
    "scheduled", "wake", "start", "decision", "finish",
    "tick_before", "tick_after",
    "t_slot", "t_batches", "t_skipped", "t_wake",
    "t_sched", "t_sim", "t_late", "t_full",
    "request_f", "request_r", "soc", "temp",
    "advice_present", "seq", "receipt", "session",
    "cap_f", "cap_r",
    "approved_f", "approved_r", "flags", "applied",
    "injected", "delay", "called", "completed",
    "terminal", "strict_stop", "steps",
]

# Original plant-step fields.
REQUIRED_STEP_FIELDS = [
    "slot", "sub", "tick_before", "tick_after",
    "sample_tick", "dispatch_ns", "status",
    "output_status", "plant_f", "plant_r",
    "steer", "mu", "grade", "mass", "initialized",
]


# Additional fields introduced in the v0.8.3 trace schema.
V083_RELEASE_EXTRA_FIELDS = [
    "gate_stop_ns",
    "gate_stop_flags",
    "history_f",
    "history_r",
]

V083_STEP_EXTRA_FIELDS = [
    "auth_flags",
    "auth_check_ns",
]

# Add the eight pre-state, post-state and sampled-state fields.
REQUIRED_STEP_FIELDS += [
    f"{group}{index}"
    for group in ("pre", "post", "sample")
    for index in range(8)
]

# Add all 32 diagnostic fields.
REQUIRED_STEP_FIELDS += [
    f"d{index}" for index in range(32)
]

# Complete v0.8.3 schemas include both legacy and additional fields.
V083_REQUIRED_RELEASE_FIELDS = (
    REQUIRED_RELEASE_FIELDS + V083_RELEASE_EXTRA_FIELDS
)

V083_REQUIRED_STEP_FIELDS = (
    REQUIRED_STEP_FIELDS + V083_STEP_EXTRA_FIELDS
)

# Supported schema versions and their required headers.
RELEASE_SCHEMAS = {
    "0.8": REQUIRED_RELEASE_FIELDS,
    "0.8.3": V083_REQUIRED_RELEASE_FIELDS,
}

STEP_SCHEMAS = {
    "0.8": REQUIRED_STEP_FIELDS,
    "0.8.3": V083_REQUIRED_STEP_FIELDS,
}




# Integer fields are parsed as integers for checking,
# but their original CSV text is retained in the records.
RELEASE_INTEGER_FIELDS = [
    "slot", "batch", "skipped", "skipped_after",
    "scheduled", "wake", "start", "decision", "finish",
    "tick_before", "tick_after",
    "t_slot", "t_batches", "t_skipped", "t_wake",
    "t_sched", "t_sim", "t_late", "t_full",
    "advice_present", "seq", "receipt", "session",
    "flags", "applied", "injected", "delay",
    "called", "completed", "terminal", "strict_stop", "steps",
]

STEP_INTEGER_FIELDS = [
    "slot", "sub", "tick_before", "tick_after",
    "sample_tick", "dispatch_ns", "status",
    "output_status", "initialized",
]


@dataclass
class MalformedRow:
    """A CSV row whose number of values does not match its header."""

    line_number: int
    expected_fields: int
    actual_fields: int
    raw_values: list[str]


@dataclass
class TraceTable:
    file_path: Path
    headers: list[str]
    rows: list[dict[str, str]]
    required_fields: tuple[str, ...]
    schema_version: str = "0.8"
    malformed_rows: list[MalformedRow] = field(default_factory=list)
    blank_rows: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def extra_columns(self) -> list[str]:
        return [name for name in self.headers if name not in self.required_fields]

    @property
    def has_errors(self):
        """Report whether structural or record-quality errors were found."""

        return bool(self.issues or self.malformed_rows)


class TraceFormatError(ValueError):
    """Raised when a trace file cannot be interpreted safely."""


def _read_trace(
    file_path,
    required_fields,
    integer_fields,
    key_fields,
    trace_name,
    schema_version,
):
    """Read one CSV trace and perform initial structural checks."""

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Trace file not found: {file_path}")

    rows = []
    issues = []
    malformed_rows = []
    blank_rows = 0
    seen_keys = set()

    with file_path.open(
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        reader = csv.reader(file)

        # The first row contains the CSV header.
        headers = next(reader, None)

        if headers is None:
            raise TraceFormatError(f"{file_path.name} is empty.")

        # Check for empty column names.
        blank_headers = [
            index for index, name in enumerate(headers)
            if not name.strip()
        ]

        if blank_headers:
            raise TraceFormatError(
                f"{file_path.name}: blank header positions "
                f"{blank_headers}"
            )

        # A duplicate header would make dictionary-based parsing ambiguous.
        duplicates = [
            name for name in set(headers)
            if headers.count(name) > 1
        ]

        if duplicates:
            raise TraceFormatError(
                f"{file_path.name}: duplicate headers {duplicates}"
            )

        # Check for all required original field names.
        missing = [
            name for name in required_fields
            if name not in headers
        ]

        if missing:
            raise TraceFormatError(
                f"{file_path.name}: missing required columns {missing}"
            )

        # Read each data record.
        for line_number, values in enumerate(reader, start=2):

            # Count completely blank rows.
            if not values or all(value == "" for value in values):
                blank_rows += 1
                continue

            # Preserve incorrectly sized records separately.
            if len(values) != len(headers):
                malformed_rows.append(
                    MalformedRow(
                        line_number=line_number,
                        expected_fields=len(headers),
                        actual_fields=len(values),
                        raw_values=values,
                    )
                )
                continue

            # Keep original CSV values as strings.
            # Do not float-convert timestamps or NaN/Inf values here.
            record = dict(zip(headers, values))
            rows.append(record)

            # Check fields that must contain integer values.
            for name in integer_fields:

                try:
                    int(record[name], 10)
                except (ValueError, TypeError):
                    issues.append(
                        f"Line {line_number}: "
                        f"{name} must be an integer; "
                        f"received {record[name]!r}"
                    )

            # Check the identifying key for this record.
            try:
                key = tuple(int(record[name], 10) for name in key_fields)
            except (ValueError, TypeError):
                continue

            if key in seen_keys:
                issues.append(
                    f"Line {line_number}: duplicate "
                    f"{trace_name} key {key}"
                )
            else:
                seen_keys.add(key)

            # Apply basic identifier bounds.
            if "slot" in record:
                if int(record["slot"], 10) < 1:
                    issues.append(
                        f"Line {line_number}: slot must be at least 1"
                    )

            if "sub" in record:
                sub = int(record["sub"], 10)

                if not 0 <= sub <= 9:
                    issues.append(
                        f"Line {line_number}: sub must be between 0 and 9"
                    )

    return TraceTable(
        file_path=file_path,
        headers=headers,
        rows=rows,
        blank_rows=blank_rows,
        malformed_rows=malformed_rows,
        issues=issues,
        required_fields=tuple(required_fields),
        schema_version=schema_version,
    )



def parse_release_csv(file_path):
    """Parse a release trace and detect its schema version."""

    file_path = Path(file_path)

    # Read the CSV header to identify its schema version.
    with file_path.open("r", newline="", encoding="utf-8-sig") as file:
        headers = next(csv.reader(file), None)

    if headers is None:
        raise TraceFormatError(f"{file_path.name} is empty.")

    # Find the newest supported schema whose required fields are present.
    schema_version = None
    required_fields = None

    for version, fields in reversed(list(RELEASE_SCHEMAS.items())):
        if all(name in headers for name in fields):
            schema_version = version
            required_fields = fields
            break

    if schema_version is None:
        missing = [
            name for name in REQUIRED_RELEASE_FIELDS
            if name not in headers
        ]

        raise TraceFormatError(
            f"{file_path.name}: missing required columns {missing}"
        )

    return _read_trace(
        file_path=file_path,
        required_fields=required_fields,
        integer_fields=RELEASE_INTEGER_FIELDS,
        key_fields=("slot",),
        trace_name="release",
        schema_version=schema_version,
    )



def parse_steps_csv(file_path):
    """Parse a plant-step trace and detect its schema version."""

    file_path = Path(file_path)

    # Read the CSV header to identify its schema version.
    with file_path.open("r", newline="", encoding="utf-8-sig") as file:
        headers = next(csv.reader(file), None)

    if headers is None:
        raise TraceFormatError(f"{file_path.name} is empty.")

    # Find the newest supported schema whose required fields are present.
    schema_version = None
    required_fields = None

    for version, fields in reversed(list(STEP_SCHEMAS.items())):
        if all(name in headers for name in fields):
            schema_version = version
            required_fields = fields
            break

    if schema_version is None:
        missing = [
            name for name in REQUIRED_STEP_FIELDS
            if name not in headers
        ]

        raise TraceFormatError(
            f"{file_path.name}: missing required columns {missing}"
        )

    return _read_trace(
        file_path=file_path,
        required_fields=required_fields,
        integer_fields=STEP_INTEGER_FIELDS,
        key_fields=("slot", "sub"),
        trace_name="plant-step",
        schema_version=schema_version,
    )




def print_report(trace):
    """Print a simple summary of the parsed trace."""

    print("\n" + "=" * 65)
    print(f"TRACE REPORT: {trace.file_path.name}")
    print("=" * 65)

    print(f"Records successfully parsed: {len(trace.rows)}")
    print(f"Blank rows: {trace.blank_rows}")
    print(f"Malformed rows: {len(trace.malformed_rows)}")
    print(f"Additional columns: {trace.extra_columns}")
    print(f"Validation issues: {len(trace.issues)}")

    if trace.malformed_rows:
        print("\nMALFORMED ROWS")

        for row in trace.malformed_rows[:5]:
            print(
                f"Line {row.line_number}: "
                f"expected {row.expected_fields} values, "
                f"received {row.actual_fields}"
            )

    if trace.issues:
        print("\nVALIDATION ISSUES")

        for issue in trace.issues[:10]:
            print(f"- {issue}")

    if not trace.has_errors:
        print("\nSTRUCTURAL CHECK: PASS")
    else:
        print("\nSTRUCTURAL CHECK: REVIEW REQUIRED")


def main():
    """Parse both trace files for one selected scenario."""

    parser = argparse.ArgumentParser(
        description="Parse v0.8 QNX release and plant-step traces."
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
        type=Path,
        default=DEFAULT_FIXTURE_DIR,
    )

    args = parser.parse_args()

    release_path = (
        args.fixture_dir / f"{args.scenario}_release.csv"
    )
    steps_path = (
        args.fixture_dir / f"{args.scenario}_steps.csv"
    )

    print("JEV v0.8 TRACE PARSER")
    print(f"Scenario: {args.scenario}")

    release = parse_release_csv(release_path)
    steps = parse_steps_csv(steps_path)

    print_report(release)
    print_report(steps)

    if release.has_errors or steps.has_errors:
        raise SystemExit(1)

    print("\nBOTH TRACE FILES PASSED INITIAL STRUCTURAL CHECKS.")


if __name__ == "__main__":
    main()
