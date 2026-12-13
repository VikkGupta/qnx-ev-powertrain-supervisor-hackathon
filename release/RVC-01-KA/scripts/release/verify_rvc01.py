"""Verify a sealed private RVC-01 directory offline without SSH or the QNX SDK."""
import argparse
import json
from pathlib import Path
import sys

from audit_rvc01 import audit, compare
from keepalive_rvc01 import samples_pass
from evidence_rvc01 import attempts, verify_manifest
from rvc01 import JOBS, identity, read


def verify(campaign):
    verify_manifest(campaign)
    plan=read(campaign/"campaign_plan.json")
    if [row["release_id"] if "release_id" in row else row["id"] for row in plan["jobs"]]!=[j.id for j in JOBS]:
        raise ValueError("Campaign plan inventory mismatch")
    summary=read(campaign/"campaign_summary.json")
    deployment=plan.get("deployment_profile")
    derived=[]
    pass_first={}
    for job,attempt,run,meta,report in attempts(campaign):
        seal_path=attempt/"attempt_seal.json"
        if seal_path.is_file():
            for name,digest in read(seal_path).items():
                file=attempt/name
                if not file.resolve().is_relative_to(attempt.resolve()) or identity(file)!=digest:
                    raise ValueError("Attempt seal differs")
        actual=audit(run,job) if run and report else {}
        if report!=actual:
            raise ValueError(f"Independent audit differs for {job.id}/{attempt.name}")
        gate=samples_pass(attempt,deployment) and meta.get("deployment_gate_pass",True) is True
        if actual.get("result")=="PASS" and meta.get("v6_result")=="PASS" and gate and attempt.name=="attempt_001":
            pass_first[job.id]=run
        derived.append({"release_id":job.id,"attempt":attempt.name,"result":actual.get("result","INCOMPLETE")})
    if len(derived)!=summary["attempted"]:
        raise ValueError("Attempt count differs")
    comparison=read(campaign/"comparisons/R01_vs_R02.json")
    if {"R01","R02"}<=pass_first.keys() and compare(pass_first["R01"],pass_first["R02"])!=comparison:
        raise ValueError("Comparison differs")
    index=read(campaign/"demo_index.json")
    expected = {key: path.relative_to(campaign).as_posix() for key,path in pass_first.items()
                if key in {"R02","R03","R07","R08"}}
    if index["mode"]!="REPLAY" or any(row["attempt_id"]!="attempt_001" for row in index["runs"]) or {
            row["release_id"]:row["run_path"] for row in index["runs"]}!=expected:
        raise ValueError("Replay selection differs")
    latest={job.id:"NOT_RUN" for job in JOBS}
    for job,attempt,run,meta,report in attempts(campaign):
        result=report.get("result","INCOMPLETE")
        gate=samples_pass(attempt,deployment) and meta.get("deployment_gate_pass",True) is True
        latest[job.id] = "FAIL" if result=="PASS" and (meta.get("v6_result")!="PASS" or not gate) else result
    expected_status = ("PASS" if all(x=="PASS" for x in latest.values())
                       and summary["postflight_identity_verified"] else "PARTIAL" if derived else "NOT_RUN")
    if summary["latest_attempt_outcomes"]!=latest or summary["status"]!=expected_status:
        raise ValueError("Summary verdict differs")
    return {"integrity":"PASS","campaign_status":expected_status,"attempts":derived}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign",type=Path,required=True)
    args=parser.parse_args()
    try:
        report=verify(args.campaign.resolve())
        print(json.dumps(report,indent=2))
        raise SystemExit(0 if report["campaign_status"]=="PASS" else 1)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print(f"Verification failed: {exc}",file=sys.stderr)
        raise SystemExit(2)
