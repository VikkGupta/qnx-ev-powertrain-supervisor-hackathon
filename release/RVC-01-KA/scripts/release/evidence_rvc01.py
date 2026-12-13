"""Produce and reverify append-only RVC-01 evidence records."""
import csv
import io
from pathlib import Path
import zipfile

from audit_rvc01 import audit, compare
from keepalive_rvc01 import samples_pass
from rvc01 import BY_ID, JOBS, identity, publish, read, safe_name, save

MANIFEST = "manifest.sha256.json"


def manifest(campaign):
    result = {}
    for path in sorted(campaign.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Linked path in campaign: {path}")
        name = path.relative_to(campaign).as_posix()
        if path.is_file() and name != MANIFEST:
            result[name] = identity(path)
    return result


def verify_manifest(campaign):
    if read(campaign/MANIFEST) != manifest(campaign):
        raise ValueError("Campaign manifest mismatch")


def attempts(campaign):
    for job in JOBS:
        folder = campaign/"attempts"/job.folder
        for attempt in sorted(folder.glob("attempt_*")):
            if not attempt.is_dir():
                continue
            launch = attempt/"launch_intent.json"
            record = attempt/"release_meta.json"
            meta = read(record) if record.is_file() else {}
            intent = read(launch) if launch.is_file() else {}
            run = attempt/safe_name(intent["directory"]) if intent.get("directory") else None
            if run is None:
                folders = [p for p in attempt.iterdir() if p.is_dir()]
                run = folders[0] if len(folders)==1 else None
            report = run/"independent_audit.json" if run else None
            derived = read(report) if report and report.is_file() else {}
            yield job, attempt, run, meta, derived


def seal(campaign, phase, lock_verified):
    records, selected, runs = [], {}, {}
    sticky = {"R02","R03","R07","R08"}
    deployment = read(campaign/"campaign_plan.json").get("deployment_profile")
    for job, attempt, run, meta, report in attempts(campaign):
        result = report.get("result","INCOMPLETE")
        gate = samples_pass(attempt,deployment) and meta.get("deployment_gate_pass",True) is True
        combined = result if result!="PASS" or (meta.get("v6_result")=="PASS" and gate) else "FAIL"
        row = {"release_id": job.id, "attempt_id": attempt.name,
               "run_path": run.relative_to(campaign).as_posix() if run else None,
               "result": combined, "runtime": report.get("runtime","UNKNOWN"),
               "v6_result": meta.get("v6_result"), "independent_result": result,
               "metrics": report.get("metrics",{}), "issues": report.get("issues",[])}
        records.append(row)
        # Fixed selection policy. A later successful attempt never replaces attempt_001.
        if attempt.name=="attempt_001" and run and combined=="PASS":
            runs[job.id] = run
            if job.id in sticky:
                selected[job.id] = {k: row[k] for k in ("release_id","attempt_id","run_path","runtime")}
    latest = {job.id: "NOT_RUN" for job in JOBS}
    first = latest.copy()
    for row in records:
        key = row["release_id"]
        latest[key] = row["result"]
        if row["attempt_id"]=="attempt_001":
            first[key]=row["result"]
    full = all(x=="PASS" for x in latest.values()) and lock_verified
    summary = {"campaign_id": campaign.name,"phase": phase,"planned": len(JOBS),
               "attempted": len(records),"native_launch_intents": sum((a/"launch_intent.json").is_file() for _,a,_,_,_ in attempts(campaign)),"complete": sum(r["runtime"]=="COMPLETE" for r in records),
               "expected_stop": sum(r["runtime"]=="EXPECTED_STOP" for r in records),
               "status": "PASS" if full else "PARTIAL" if records else "NOT_RUN",
               "postflight_identity_verified": lock_verified,"latest_attempt_outcomes": latest,
               "failed_attempts": sum(r["result"]=="FAIL" for r in records),
               "incomplete_attempts": sum(r["result"]=="INCOMPLETE" for r in records),
               "not_run": sum(x=="NOT_RUN" for x in latest.values()),
               "first_attempt_outcomes": first,"attempts": records}
    comparison = compare(runs["R01"],runs["R02"]) if {"R01","R02"} <= runs.keys() else {
        "status":"UNAVAILABLE","reason":"Both first attempts must pass and be sealed"}
    save(campaign/"comparisons/R01_vs_R02.json",comparison)
    save(campaign/"campaign_summary.json",summary)
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=("release_id","attempt_id","run_path","result","runtime","v6_result","independent_result"),
                          extrasaction="ignore")
    writer.writeheader()
    for job in JOBS:
        matching = [r for r in records if r["release_id"]==job.id]
        writer.writerows(matching or [{"release_id":job.id,"result":"NOT_RUN"}])
    publish(campaign/"campaign_summary.csv",stream.getvalue().encode())
    save(campaign/"demo_index.json",{"schema_version":1,"mode":"REPLAY","campaign_id":campaign.name,
                                    "selection_policy":"Explicit release IDs and attempt_001 only; no automatic replacement",
                                    "runs":list(selected.values()), "comparison":"comparisons/R01_vs_R02.json"})
    publish(campaign/"README.md",b"# RVC-01 private evidence\n\nRe-audit with verify_rvc01.py --campaign PATH.\n"
            b"Raw traces document a synthetic-model experiment. Keep private pending redaction review.\n")
    save(campaign/MANIFEST,manifest(campaign))
    verify_manifest(campaign)
    return summary


def make_zip(campaign, destination):
    verify_manifest(campaign)
    if destination.exists():
        raise FileExistsError(destination)
    expected=read(campaign/MANIFEST)
    with zipfile.ZipFile(destination,"x",compression=zipfile.ZIP_DEFLATED) as archive:
        for name in [*expected,MANIFEST]:
            archive.write(campaign/name,name)
    import hashlib
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() is not None or len(archive.namelist())!=len(expected)+1:
            raise ValueError("Archive CRC or inventory failed")
        if archive.read(MANIFEST)!=(campaign/MANIFEST).read_bytes():
            raise ValueError("Archived manifest changed")
        for name, entry in expected.items():
            with archive.open(name) as stream:
                digest=hashlib.file_digest(stream,"sha256").hexdigest()
            if digest!=entry["sha256"] or archive.getinfo(name).file_size!=entry["bytes"]:
                raise ValueError(f"Archive member changed: {name}")
