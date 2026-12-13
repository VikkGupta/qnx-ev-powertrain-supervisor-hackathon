"""External keepalive declaration and sampled process-state evidence.
Does not start/stop workers or establish continuous residency or physical CPU affinity.
"""
from datetime import datetime, timezone
import re
from rvc01 import read, save

PATTERN = re.compile(r"enabled-external-cpu0-priority1r-pid-([1-9][0-9]{0,9})")


def declared_pid(deployment):
    value = (deployment or {}).get("keepalive", "unknown")
    if value in {"disabled", "unknown"}:
        return None
    m = PATTERN.fullmatch(value) if isinstance(value, str) else None
    if not m or deployment.get("vcpu_ram") != "1 vCPU / 1024 MiB":
        raise ValueError("External keepalive requires 1 vCPU / 1024 MiB and enabled-external-cpu0-priority1r-pid-<PID>")
    return int(m[1])


def valid_sample(record, pid):
    if not isinstance(record, dict) or record.get("pid") != pid or record.get("exit") != 0:
        return False
    output = record.get("console", "")
    if not isinstance(output, str):
        return False
    rows = [line.split() for line in output.splitlines() if re.match(r"^\s*"+str(pid)+r"\s+\d+\s",line)]
    return (len(rows)==1 and len(rows[0])>=5 and rows[0][1:5] in
            (["1","proc/boot/sh","1r","READY"],["1","proc/boot/sh","1r","RUNNING"]))


def sample(remote, attempt, stage, pid):
    if stage not in {"before", "after"}:
        raise ValueError("Invalid keepalive sample stage")
    record = {"pid":pid,"utc":datetime.now(timezone.utc).isoformat(),"command":f"pidin -p {pid}"}
    try:
        console, code = remote.command(record["command"],20)
        record.update(console=console,exit=code)
    except Exception as exc:
        record.update(error=f"{type(exc).__name__}: {exc}",exit=None)
    record["pass"] = valid_sample(record,pid)
    save(attempt/f"keepalive_{stage}.json",record)
    return record["pass"]


def samples_pass(attempt, deployment):
    pid=declared_pid(deployment)
    if pid is None:
        return True
    try:
        for stage in ("before","after"):
            record=read(attempt/f"keepalive_{stage}.json")
            if not valid_sample(record,pid) or record.get("pass") is not True or record.get("command") != f"pidin -p {pid}":
                return False
        return True
    except (OSError,ValueError,TypeError):
        return False
