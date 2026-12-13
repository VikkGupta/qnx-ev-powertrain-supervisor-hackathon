"""Run the final RVC-01 campaign with the pinned V6 coordinator."""
import argparse
from datetime import datetime, timezone
from types import SimpleNamespace
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys

from audit_rvc01 import audit
from keepalive_rvc01 import declared_pid, sample
from custody_rvc01 import AttemptRemote, disk_check, ensure_idle, pin_remote, unit_checks
from evidence_rvc01 import attempts, make_zip, seal, verify_manifest
from rvc01 import BY_ID, JOBS, PROFILE_KEYS, ROOT, TOLERANCES, identity, load_v6, local_lock, publish, read, safe_name, save

# Prevent imports and V6 child processes from adding Python caches to the frozen root.
sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def now():
    return datetime.now(timezone.utc).isoformat()


def plan_commands(v6, job):
    # Non-executable example identity. V6 generates a new session and path for each launch.
    sid = 0 if job.peer=="none" else 123456789
    executable, command = v6.make_command(job.case,job.seconds,job.drive,3,sid,f"{job.case}_{sid}_DRYRUN",priority=22)
    if executable!=job.binary:
        raise ValueError(f"V6 binary mismatch for {job.id}")
    peer = None
    if job.peer=="jev":
        peer=["integration/jev_udp_adapter.py","--v2","--mode","adaptive","--estimator","v095-adaptive","--optimizer","fast"]
        if job.case=="T06":
            peer+=["--fault","M2","--seed","731"]
        if job.case=="T01":
            peer+=["--drop-after","180","--recover-after","240"]
    elif job.peer!="none":
        peer=["scripts/rc1r/fault_peer_v2.py","--case",job.variant or job.peer]
    if peer:
        peer += ["--bind",v6.BIND,"--peer",v6.HOST,"--port",str(v6.PORT),"--session","<fresh>","--log","<attempt log>"]
    return {"target":command,"peer_argv_template":peer,"fresh_restart":job.case=="T02"}


def profile(path):
    if path is None:
        raise ValueError("Provide --profile with the observed host/VM deployment settings")
    doc=read(path)
    if not isinstance(doc,dict) or any(not isinstance(doc.get(key),str) or not doc[key].strip() or doc[key].startswith("REPLACE") for key in PROFILE_KEYS):
        raise ValueError("Missing or invalid deployment profile fields")
    declared_pid(doc)
    return {key:doc[key] for key in PROFILE_KEYS}


def local_environment(root):
    git={}
    if (root/".git").exists() and shutil.which("git"):
        for key,args in {"commit":["rev-parse","HEAD"],"dirty":["status","--short"]}.items():
            result=subprocess.run(["git","-C",str(root),*args],capture_output=True,text=True,timeout=15,check=True)
            git[key]=result.stdout.strip()
    return {"host_platform": platform.platform(),"git":git,"python":sys.version}


def udp_check(v6):
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        sock.bind((v6.BIND,v6.PORT))


def preflight(remote,v6,root,lock,folder,native_units,needed_seconds):
    root_report, rc = remote.command("id",20)
    if rc or not re.search(r"\buid=0(?:\(root\))?\b",root_report):
        raise RuntimeError("Root launch identity unavailable")
    uname,rc=remote.command("uname -s && uname -r && uname -p",20)
    if rc or not re.search(r"(?mi)^\s*QNX\s+8(?:\.\d+)+\s+x86_64\b",uname):
        raise RuntimeError("Expected QNX 8 x86-64 identity not observed")
    processes=ensure_idle(remote)
    report=disk_check(remote,v6,root,needed_seconds)
    if folder:
        publish(folder/"pidin.txt",processes.encode())
        save(folder/"storage.json",report)
    if not report["pass"]:
        raise RuntimeError("Host or target free space below budget")
    remote_files=pin_remote(remote,v6.REMOTE,lock["local_binaries"])
    if native_units:
        unit_checks(remote,v6.REMOTE,folder)
    return {**lock,"remote_binaries":remote_files}, {"root_identity":root_report,"qnx":uname,
             "target":v6.HOST,"host_bind":v6.BIND,"udp_port":v6.PORT,"storage":report,
             "native_component_checks": "PASS" if native_units else "NOT_RUN"}


def execute_job(root,campaign,job,v6,co,remote,sessions,reclaim,attempt_number, deployment=None):
    case_folder=campaign/"attempts"/job.folder
    attempt=case_folder/f"attempt_{attempt_number:03}"
    ensure_idle(remote)
    udp_check(v6)
    storage=disk_check(remote,v6,root,job.seconds)
    attempt.mkdir(parents=True,exist_ok=False)
    save(attempt/"storage.json",storage)
    if not storage["pass"]:
        save(attempt/"prelaunch_error.json",{"error":"Insufficient storage","run_launched":False})
        raise RuntimeError(f"{job.id} storage gate failed")
    ka_pid=declared_pid(deployment)
    if ka_pid is not None and not sample(remote,attempt,"before",ka_pid):
        save(attempt/"prelaunch_error.json",{"error":"External keepalive sample failed","run_launched":False})
        raise RuntimeError(f"{job.id} keepalive prelaunch gate failed")
    release={**job.record(),"release_id":job.id,"attempt_id":attempt.name,"started_utc":now(),
             "peer_argv_template":plan_commands(v6,job)["peer_argv_template"]}
    save(attempt/"release_meta.json",release)
    bridge=AttemptRemote(remote,v6,job,attempt,sessions)
    # Capture and validate the actual argv V6 hands to Popen, before starting that peer.
    original_subprocess=v6.subprocess
    launches=0
    def spawn(argv, **kwargs):
        nonlocal launches
        launches+=1
        if job.peer=="none" or launches>(2 if job.case=="T02" else 1):
            raise ValueError("Unexpected peer launch")
        if argv[:2]!=[sys.executable,"-u"] or Path(kwargs["cwd"]).resolve()!=root.resolve():
            raise ValueError("Unexpected peer interpreter or working directory")
        log=Path(argv[-5] if job.case in {"T06","T01"} else argv[-1])
        session=argv[argv.index("--session")+1]
        if (not re.fullmatch(r"[1-9][0-9]{0,19}",session) or log.parent.parent!=attempt or
                log.name!=f"advisor{launches}.jsonl"):
            raise ValueError("Unexpected peer log or session")
        common=["--bind",v6.BIND,"--peer",v6.HOST,"--port",str(v6.PORT),
                "--session",session,"--log",str(log)]
        if job.peer=="jev":
            expected=[str(root/"integration/jev_udp_adapter.py"),"--v2","--mode","adaptive",
                      "--estimator","v095-adaptive","--optimizer","fast",*common]
            expected+=({"T06":["--fault","M2","--seed","731"],
                        "T01":["--drop-after","180","--recover-after","240"]}.get(job.case,[]))
        else:
            expected=[str(root/"scripts/rc1r/fault_peer_v2.py"),"--root",str(root),
                      "--case",job.variant or job.peer,*common]
        if argv[2:]!=expected:
            raise ValueError("Peer argv differs from pinned plan")
        save(attempt/f"peer_launch_{launches:02}.json",{"utc":now(),"argv":argv,"session":session})
        return original_subprocess.Popen(argv,**kwargs)
    v6.subprocess=SimpleNamespace(Popen=spawn,STDOUT=original_subprocess.STDOUT,
                                  TimeoutExpired=original_subprocess.TimeoutExpired)
    try:
        directory,result,fatal=v6.run_one(co,root,attempt,bridge,job.case,job.variant,opt="fast",priority=22)
    finally:
        v6.subprocess=original_subprocess
    deployment_ok = ka_pid is None or sample(remote,attempt,"after",ka_pid)
    verified=audit(directory,job)
    save(directory/"independent_audit.json",verified)
    release.update(finished_utc=now(),v6_result=result["result"],infrastructure_fatal=bool(fatal),
                   completion_confirmed=bridge.finished is not None,launch_attempted=bridge.name is not None,
                   deployment_gate_pass=deployment_ok)
    save(attempt/"release_meta.json",release)
    success=deployment_ok and not fatal and result["result"]=="PASS" and verified["result"]=="PASS"
    # Sync all artifacts and publish per-attempt custody before optional removal.
    attempt_files={}
    for file in sorted(attempt.rglob("*")):
        if file.is_file():
            with file.open("rb+") as stream:
                os.fsync(stream.fileno())
            attempt_files[file.relative_to(attempt).as_posix()]=identity(file)
    save(attempt/"attempt_seal.json",attempt_files)
    if reclaim and success:
        bridge.reclaim(directory)
    print(f"{job.id} {attempt.name}: V6={result['result']}, independent={verified['result']}, runtime={verified['runtime']}, deployment_gate={deployment_ok}",flush=True)
    return success


def cli(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    for mode in ("list","dry-run","local-check","preflight","run"):
        modes.add_argument("--"+mode,action="store_true")
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--native-units",action="store_true",help="With --preflight, explicitly execute four native component checks")
    parser.add_argument("--resume")
    parser.add_argument("--only",nargs="+",choices=BY_ID)
    parser.add_argument("--retry",action="store_true")
    parser.add_argument("--reclaim-verified",action="store_true")
    a=parser.parse_args(argv)
    if ((a.resume and not a.only) or
        ((a.resume or a.only or a.retry or a.reclaim_verified) and not a.run) or
        (a.retry and not a.resume) or (a.native_units and not a.preflight)):
        parser.error("Use --resume with --run --only; --retry requires --resume; --native-units is for --preflight")
    root=a.root.resolve()
    evidence=root/"evidence/final/RVC-01"
    if a.list:
        print(f"RVC-01 | {len(JOBS)} jobs | {sum(j.seconds for j in JOBS)} s | {evidence}")
        for job in JOBS:
            print(f"{job.id:6} {job.case:5} {job.label:16} {job.seconds:3} s S{job.drive:02}/U3 "
                  f"FIFO22 qnx-hrt strict | {job.peer}/{job.optimizer or 'n/a'} | {job.binary}")
        return 0
    lock=local_lock(root,a.run or a.native_units or a.local_check)
    v6,co=load_v6(root)
    if a.local_check:
        print(json.dumps(lock,indent=2))
        return 0
    if a.dry_run:
        for j in JOBS:
            print(json.dumps({**j.record(),**plan_commands(v6,j)}))
        return 0
    if a.preflight and not a.native_units:
        udp_check(v6)
        remote=v6.Remote()
        try:
            checked,env=preflight(remote,v6,root,lock,None,False,max(j.seconds for j in JOBS))
            print(json.dumps({"identities":checked,"environment":env},indent=2))
        finally:
            remote.close()
        return 0
    deployment=profile(a.profile) if a.run else None
    requested=set(a.only or BY_ID)
    jobs=[j for j in JOBS if j.id in requested]
    campaign=evidence/safe_name(a.resume) if a.resume else None
    if a.run and input("Type RUN RVC-01 to launch fresh native QNX tests: ").strip()!="RUN RVC-01":
        return 2
    if a.preflight and input("Type RUN UNITS to launch four native component checks: ").strip()!="RUN UNITS":
        return 2
    if a.reclaim_verified and input("Type RECLAIM VERIFIED to remove only newly verified passing run traces: ").strip()!="RECLAIM VERIFIED":
        return 2
    evidence.mkdir(parents=True,exist_ok=True)
    guard=evidence/".campaign-active"
    guard.mkdir(exist_ok=False)
    try:
        if a.preflight:
            folder=evidence/("preflight_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_")+secrets.token_hex(4))
            folder.mkdir()
            udp_check(v6)
            remote=v6.Remote()
            try:
                checked,env=preflight(remote,v6,root,lock,folder,True,max(j.seconds for j in JOBS))
                save(folder/"baseline_lock.json",checked)
                save(folder/"environment.json",env)
                print(folder)
            finally:
                remote.close()
            return 0
        return run_campaign(a, root, evidence, campaign, jobs, deployment, lock, v6, co)
    finally:
        guard.rmdir()


def run_campaign(a,root,evidence,campaign,jobs,deployment,lock,v6,co):
    prior={}
    sessions=set()
    plan={"schema_version":1,"jobs":[{**j.record(),**plan_commands(v6,j)} for j in JOBS],
          "comparison_tolerances":TOLERANCES,"deployment_profile":deployment,
          "requested_seconds":sum(j.seconds for j in JOBS),"fresh_executions_only":True}
    if campaign is not None:
        verify_manifest(campaign)
        if read(campaign/"campaign_plan.json")!=plan:
            raise ValueError("Resume plan or deployment profile differs")
        baseline=read(campaign/"baseline_lock.json")
        if any(baseline[k]!=value for k,value in lock.items()):
            raise ValueError("Resume local frozen identity or orchestrator/interpreter differs")
        uncertain=False
        for job,attempt,run,meta,report in attempts(campaign):
            prior[job.id]=int(attempt.name.split("_")[1])
            intent=attempt/"launch_intent.json"
            if intent.is_file():
                sid=int(read(intent)["session"])
                if sid:
                    sessions.add(sid)
                uncertain |= not meta.get("completion_confirmed",False)
        if any(j.id in prior for j in jobs) and not a.retry:
            raise ValueError("Existing attempts require explicit --retry")
        if uncertain and input("Confirm the VM console has no unfinished EVG execution. Type CONSOLE IDLE: ").strip()!="CONSOLE IDLE":
            return 2
    else:
        campaign=evidence/("RVC-01_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_")+secrets.token_hex(4))
        campaign.mkdir(exist_ok=False)
        save(campaign/"campaign_plan.json",plan)
    phase="phase_"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_")+secrets.token_hex(3)
    folder=campaign/"preflight"/phase
    folder.mkdir(parents=True)
    save(folder/"run_plan_lock.json",identity(campaign/"campaign_plan.json"))
    save(folder/"selection.json",{"release_ids":[j.id for j in jobs],"retry":a.retry,"started_utc":now()})
    remote=None
    checked=None
    final_verified=False
    errors=[]
    print(campaign,flush=True)
    try:
        udp_check(v6)
        remote=v6.Remote()
        checked,env=preflight(remote,v6,root,lock,folder,True,max(j.seconds for j in jobs))
        if a.resume and baseline!=checked:
            raise ValueError("Resume remote baseline differs")
        if not a.resume:
            publish(folder/"BUILD_SHA256.json",(root/"build/qnx/BUILD_SHA256.json").read_bytes())
            save(campaign/"baseline_lock.json",checked)
            save(campaign/"environment.json",{"declared_profile":deployment,**local_environment(root),**env})
        save(folder/"phase_environment.json",env)
        for job in jobs:
            if not execute_job(root,campaign,job,v6,co,remote,sessions,a.reclaim_verified,prior.get(job.id,0)+1,deployment):
                errors.append(f"{job.id} stopped the phase; inspect sealed attempt before resuming")
                break
    except (Exception,KeyboardInterrupt) as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        if remote and checked:
            try:
                after=local_lock(root,True)
                post={**after,"remote_binaries":pin_remote(remote,v6.REMOTE,after["local_binaries"])}
                final_verified=checked==post
                save(folder/"postflight.json",{"identities":post,"verified":final_verified})
                if not final_verified:
                    errors.append("Postflight baseline differs")
            except (Exception,KeyboardInterrupt) as exc:
                errors.append(f"Postflight failed: {exc}")
        if remote:
            try:
                remote.close()
            except Exception as exc:
                errors.append(f"SSH close failed: {exc}")
        save(folder/"phase_result.json",{"finished_utc":now(),"errors":errors})
        status=seal(campaign,phase,final_verified and not errors)
        archive=campaign.with_name(campaign.name+"_"+phase+".zip")
        make_zip(campaign,archive)
        print(f"{status['status']} | {archive}",flush=True)
        for error in errors:
            print(error,file=sys.stderr)
    return 0 if status["status"]=="PASS" else 1


if __name__=="__main__":
    try:
        raise SystemExit(cli())
    except (Exception,KeyboardInterrupt) as exc:
        print(f"RVC-01 stopped: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(1)
