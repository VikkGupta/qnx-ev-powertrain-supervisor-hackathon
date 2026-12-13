"""Pinned release inputs, ordered matrix, and evidence primitives."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from dataclasses import dataclass, asdict

ROOT = Path(os.environ.get("RVC01_ROOT", r"C:\QNX\EVG_v0.9.5-RC1-R"))
SOURCE = "3fc38c0161b67dce8a371e5c3438265668943d22c5347350288e380db8718514"
RUNNER = "0a37442af078e8974a2920fd03ba8282e477760d2b81b1159b7a1fcc9245792e"
BINARIES = {
    "evg_qnx_rt_app": ("fc13596e6b465b1adf9e6084dfb0a8b36ccc11d691f33b1ee7225f69223aba1c", 94104),
    "evg_qnx_rt_app_endurance": ("3780dad215f36498a16690302cfb6c253a97649c9c100a4d38e2cd51527a8739", 94104),
    "evg_qnx_rt_app_wake_test": ("039f7be75d64a0db31656405224225bc9131184b74102c665089eb776546ba45", 94128),
}
UNITS = {"test_link_v2": "Link v2: 52/52 passed", "test_runtime_timer": "PASS runtime timer: 24 checks",
         "test_v0931": "19796", "test_measurement": "(7 checks)"}
FILES = ("runtime.txt", "exit.txt", "batches.csv", "timing.csv")
FAULTS = ("wrong-session", "bad-beta", "replay", "stale", "unknown-source", "wrong-version", "bad-hash",
          "oversize", "nan-beta", "inf-beta", "bad-status", "truncated")
PROFILE_KEYS = ("vbs_memory_integrity", "vmware_monitor", "vcpu_ram", "power_mode", "affinity", "load", "keepalive")
TOLERANCES = {"distance_m": 1e-6, "wheel_wh": 1e-6, "demand_nm": 1e-8, "speed_mps": 1e-6}


@dataclass(frozen=True)
class Job:
    id: str
    case: str
    label: str
    peer: str
    seconds: int = 24
    drive: int = 1
    variant: str | None = None

    @property
    def binary(self):
        return "evg_qnx_rt_app" + {"T05": "_wake_test", "L180": "_endurance"}.get(self.case, "")

    @property
    def folder(self):
        return self.id + "_" + self.label

    @property
    def optimizer(self):
        return "fast" if self.peer == "jev" else None

    def record(self):
        return {**asdict(self), "binary": self.binary, "optimizer": self.optimizer,
                "optimizer_applicable": self.optimizer is not None, "uncertainty": 3,
                "priority": 22, "timer": "qnx-hrt", "timer_tolerance_ns": 10_000, "mode": "strict"}


JOBS = (
    Job("R01", "S24", "nominal", "none"), Job("R02", "N24", "adaptive", "jev"),
    Job("R03", "T02", "restart", "jev"),
    *(Job(f"R04.{i:02}", "T04", f, "fault", variant=f) for i, f in enumerate(FAULTS, 1)),
    Job("R05", "T09", "lease", "lease-probe"), Job("R06", "T07", "constraint", "constraint"),
    Job("R07", "T05", "expected-stop", "none", 5),
    Job("R08", "L180", "endurance", "jev", 180, 12),
    Job("R09", "T06", "M2", "jev", variant="M2"), Job("R10", "T01", "dropout", "jev"),
)
BY_ID = {job.id: job for job in JOBS}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    return {"sha256": sha(path), "bytes": path.stat().st_size}


def read(path):
    return json.loads(path.read_bytes())


def publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def save(path, value):
    publish(path, (json.dumps(value, indent=2, allow_nan=False, sort_keys=True) + "\n").encode())


def local_lock(root, include_units):
    source = root / "PACKAGE_SHA256.json"
    runner = root / "run_remaining_rc1r_v6.py"
    if sha(source) != SOURCE or sha(runner) != RUNNER:
        raise ValueError("Pinned source manifest or V6 runner digest differs")
    files = read(source)
    mismatches = [n for n, digest in files.items()
                  if not (root/n).is_file() or sha(root/n) != digest]
    if len(files) != 311 or mismatches:
        raise ValueError(f"Frozen source lock failed ({len(files)} entries): {mismatches}")
    build_dir = root / "build/qnx"
    build = read(build_dir / "BUILD_SHA256.json")
    if build["source_manifest_sha256"] != SOURCE:
        raise ValueError("Native build is tied to a different source manifest")
    binaries = {}
    for name in (*BINARIES, *(UNITS if include_units else ())):
        expected = build["binaries"][name]
        actual = identity(build_dir / name)
        if actual != expected or (name in BINARIES and (actual["sha256"], actual["bytes"]) != BINARIES[name]):
            raise ValueError(f"Native build identity mismatch: {name}")
        binaries[name] = actual
    tools = {p.name: sha(p) for p in Path(__file__).parent.glob("*.py")}
    return {"source_manifest_sha256": SOURCE, "source_files": len(files), "v6_sha256": RUNNER,
            "advisor_dependencies": {n: digest for n, digest in files.items()
                                     if n.startswith(("integration/", "config/", "scripts/rc1r/"))},
            "local_binaries": binaries, "build_manifest": identity(build_dir/"BUILD_SHA256.json"),
            "orchestration_sha256": tools, "python": sys.version}


def load_v6(root):
    path = root / "run_remaining_rc1r_v6.py"
    if sha(path) != RUNNER:
        raise ValueError("V6 runner digest differs")
    sys.path.insert(0, str(root / "scripts/rc1r"))
    def load(name, file):
        spec = importlib.util.spec_from_file_location(name, file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    v6 = load("pinned_v6", path)
    co = load("pinned_target_tests", root/"scripts/rc1r/target_tests.py")
    if tuple(v6.FAULTS) != FAULTS or any(co.CASES[j.case] != (j.seconds, j.drive, 3) for j in JOBS):
        raise ValueError("RVC-01 matrix differs from the frozen scenario catalogue")
    return v6, co


def safe_name(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", name):
        raise ValueError(f"Invalid evidence name: {name!r}")
    return name
