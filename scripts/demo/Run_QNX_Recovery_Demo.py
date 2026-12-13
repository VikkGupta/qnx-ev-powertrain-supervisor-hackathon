#!/usr/bin/env python3
"""Fresh 24-second native R03 advisor kill/restart demonstration; separate from final RVC-01 evidence.
Run on Windows with Python 3.12 and Paramiko. Does not rebuild or reclaim files.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
from datetime import datetime, timezone

sys.dont_write_bytecode = True
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
DEVICE = '/dev/hd1t179'
MOUNT = '/data/evg_rc1r_admin'
PINS = {
    'audit_rvc01.py':'01b628ee7fe88a1105c7397d38b0ca7575dd1b87f97f8719d8da127b46cc7ab9',
    'custody_rvc01.py':'9a96114ae1f8c4c0614164c9008046b9d101586ffff55dfe40234025f403b137',
    'evidence_rvc01.py':'585540cbaeea4ff4bb08b424e10a5b195f88e1da8791fa77cdd90aea5fe830c6',
    'export_studio_rvc01.py':'e7b72bde4072ab3e438c77ea23b518b3b83d2e7f1b9a90c2f5eab6d4627b9fc1',
    'keepalive_rvc01.py':'769083b76786d93561739f821b95ee8ffdd2ac2af3a152ea7ec176daea52b0fe',
    'run_rvc01.py':'5fc7ed15b3cf6db4edd1cf75c7d5eef63c983f32e66a825236b4085cf962c214',
    'rvc01.py':'9ed1d12e5079b5cf098cb556da3d31d0444c5685b5b2cdc362727a3eaf7e65fe',
    'verify_rvc01.py':'6c6d1c094074fb0c2a6252c8a229b470b882d33263bb629cd19ae9a4801418fc',
}
BUILD_PIN = 'e2b405cb8dbf19ecfd983961b76870ec5c2ffd0f819077e058ca8308c449f82f'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def say(message):
    print(message, flush=True)

def check_mount(text):
    rows = [l.split() for l in text.splitlines() if re.match(r'^\s*\S+\s+on\s+\S+\s+type\s+',l)]
    matches = [r for r in rows if r[2] == MOUNT]
    if len(matches) != 1 or matches[0][:5] != [DEVICE,'on',MOUNT,'type','qnx6']:
        raise RuntimeError('New disk is not mounted at EVG path. Restore mount in QNX root console; do NOT format.')

def free_on_disk(text):
    rows = [l.split() for l in text.splitlines() if l.split() and l.split()[0]==DEVICE]
    if len(rows)!=1 or len(rows[0])!=6:
        raise RuntimeError('Missing or ambiguous target disk row')
    _, total, used, free, capacity, _ = rows[0]
    if not all(x.isdecimal() for x in (total,used,free)) or not re.fullmatch(r'\d+%',capacity):
        raise RuntimeError('Malformed target disk row')
    if int(total)<900*1024 or int(used)>int(total) or int(free)>int(total):
        raise RuntimeError('Unexpected disk capacity')
    return int(free)*1024

def checked_storage(remote):
    mount,rc=remote.command('mount',20)
    if rc: raise RuntimeError('mount query failed')
    check_mount(mount)
    df,rc=remote.command('df -kP '+MOUNT,20)
    if rc: raise RuntimeError('df query failed')
    return free_on_disk(df),mount+'\n'+df

def load(repo):
    root=repo/'release/EVG_v0.9.5-RC1-R'
    tools=repo/'release/RVC-01-KA/scripts/release'
    for name,pin in PINS.items():
        if sha(tools/name)!=pin: raise RuntimeError('Orchestration hash differs: '+name)
    if sha(root/'build/qnx/BUILD_SHA256.json')!=BUILD_PIN: raise RuntimeError('Build manifest differs')
    sys.path.insert(0,str(tools))
    import run_rvc01 as rvc
    lock=rvc.local_lock(root,True)
    v6,co=rvc.load_v6(root)
    if v6.REMOTE!=MOUNT: raise RuntimeError('Unexpected frozen target path')
    return root,rvc,lock,v6,co

def install_display(rvc,v6):
    # No extra target polling or file I/O in controller. The existing V6 advisor
    # reader already reads the latest complete local JSONL record during its loop.
    original=v6.read_last
    last_time=-2.0
    last_file=None
    def observe(path):
        nonlocal last_time,last_file
        row=original(path)
        if row:
            t=row.get('model_ns'); speed=row.get('vx'); source=row.get('source')
            if isinstance(t,int) and isinstance(speed,(int,float)) and math.isfinite(speed) and isinstance(source,int):
                seconds=t/1e9
                new_file=path.name!=last_file
                if new_file or seconds>=last_time+2:
                    last_time=seconds;last_file=path.name
                    say(f'  QNX observation | {path.name} | model {seconds:5.2f} s | speed {speed*3.6:6.1f} km/h')
        return row
    v6.read_last=observe
    original_launch=rvc.AttemptRemote.launch
    def launch(self,cmd):
        tag=original_launch(self,cmd)
        say('\n[NATIVE LAUNCH] SSH launch request sent to QNX target')
        say('  evg_qnx_rt_app | 100 Hz | strict mode | live JEV advisory')
        say('  Real Windows JEV process will be killed at about 10 model seconds.')
        say('  Advisor stays offline for 1.5 s, then restarts. QNX is not restarted.')
        say('  Live observations pause while advisor is absent; continuous EVG execution is checked after collection.')
        return tag
    rvc.AttemptRemote.launch=launch

def show_result(rvc,folder):
    files=list(folder.glob('attempts/R03_restart/attempt_001/*/independent_audit.json'))
    if len(files)!=1:
        say('No unique native audit report was collected.');return
    report=rvc.read(files[0]); runtime=files[0].parent/'runtime.txt'
    say('\n=== ACTUAL QNX RUNTIME REPORT (selected lines) ===')
    if runtime.is_file():
        for line in runtime.read_text(encoding='utf-8').splitlines():
            if line.startswith(('Scheduler:','Timer backend:','Runtime identity:','Run mode:', 'Starting ','JEV summary:', 'Allocation summary:', 'Elapsed-time counter:', 'RUNTIME BENCHMARK')) or line.strip().startswith(('Completed OS cycles','Completed plant substeps','Simulated model time','release deadline misses','batch execution overruns','missed release slots')):
                say(line)
    m=report.get('metrics',{})
    say('\n=== INDEPENDENT TRACE AUDIT ===')
    say('Audit: '+str(report.get('result','UNKNOWN')))
    for k,label in [('completed_batches','Completed control cycles'),('executed_steps','Plant integration steps'),('maximum_response_ms','Maximum response (ms)'),('coverage','Advisory coverage (fraction)')]:
        if k in m: say(f'{label}: {m[k]}')
    # All results below are from collected target traces, not live status guesses.
    for event in m.get('restart_events',[]):
        say(f"Advisor {event.get('event','?')} | Windows PID {event.get('pid','?')}")
    if 'restart_gap_ms' in m: say(f"Observed host kill-to-new-observation gap: {m['restart_gap_ms']/1000:.3f} s")
    for k,label in [('shortfall_steps','Torque-shortfall plant steps'),('minimum_margin_ms','Minimum completion margin (ms)')]:
        if k in m: say(f'{label}: {m[k]}')
    batch_file=files[0].parent/'batches.csv'
    if batch_file.is_file():
        with batch_file.open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
        fallback=[int(x['slot']) for x in rows if int(x['advised_steps'])==0 and int(x['steps'])==10]
        say(f'Completed batches with no JEV advice: {len(fallback)}')
    for issue in report.get('issues',[]): say('  Issue: '+str(issue))

R08_ID='RVC-01_20261213T002251Z_f781123f'
R08_PINS={
    'timing.csv':'14a1f229e12682b7a0bf9a3f0e73c21ec1a86771b491616d559584affa03dc6a',
    'runtime.txt':'0176f1ff573b2446f1cf285089aca592526b437a1807b9defb51c727cfa2b893',
    'independent_audit.json':'d66aae6e17c5581ba27254da598770129d2cafd3fbd6b6a22726fc5213be3fef',
}

def timing_proof(repo):
    folder=repo/'evidence/release_campaign'/R08_ID/'runs/R08'
    for name,pin in R08_PINS.items():
        if sha(folder/name)!=pin: raise RuntimeError('R08 evidence differs: '+name)
    with (folder/'timing.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    if len(rows)!=18000: raise RuntimeError('Wrong number of timing records')
    period=10_000_000; origin=int(rows[0]['deadline_ns']); responses=[]; wakes=[]
    session=rows[0]['session']
    for i,row in enumerate(rows,1):
        d,w,dec,cg,g,end=(int(row[k]) for k in ('deadline_ns','wake_ns','decision_ns','last_committed_gate_ns','last_gate_ns','finish_ns'))
        if not (int(row['slot'])==i and row['session']==session and d==origin+(i-1)*period and d<=w<=dec<=cg<=g<=end<d+period and int(row['steps'])==10 and all(row[k]=='1' for k in ('completed','timing_valid','wait_ok')) and all(row[k]=='0' for k in ('gate_flags','wait_error','skipped_after'))):
            raise RuntimeError(f'Invalid R08 timing record at slot {i}')
        responses.append(end-d);wakes.append(w-d)
    report=json.loads((folder/'independent_audit.json').read_text(encoding='utf-8'));m=report['metrics']
    if report['result']!='PASS' or m['completed_batches']!=len(rows) or abs(m['maximum_response_ms']-max(responses)/1e6)>1e-9: raise RuntimeError('Independent audit mismatch')
    say('EVG-JEV | RECORDED NATIVE QNX TIMING EVIDENCE (NOT LIVE)')
    say('R08 | 180 seconds | 18,000 control cycles | 10 ms deadline')
    say('Evidence hash checks: PASS | independent timing recomputation: PASS')
    for line in (folder/'runtime.txt').read_text(encoding='utf-8').splitlines():
        if line.startswith(('Scheduler:','Timer backend:','Elapsed-time counter:')): say(line)
    say('Completed cycles: '+str(len(rows)))
    say(f'Maximum release lateness: {max(wakes)/1e6:.6f} ms')
    say(f'Maximum schedule-to-completion response: {max(responses)/1e6:.6f} ms')
    say(f'Minimum completion margin: {(period-max(responses))/1e6:.6f} ms')
    say('Release-to-completion deadline violations: 0')
    say('Response-time histogram (ms; original native trace):')
    for lo,hi in [(0,1),(1,2),(2,5),(5,9),(9,10)]:
        n=sum(lo*1e6<=r<hi*1e6 for r in responses)
        say(f' {lo:2}-{hi:2} ms | {"#"*round(36*n/len(rows)):<36} {n:5d}')
    say('Scope: observed QNX VM timing only; not a hard-real-time guarantee or kernel trace.')
    return 0

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path(r'C:\QNX\FINAL_SUBMISSION\repo'))
    p.add_argument('--keepalive-pid',type=int)
    p.add_argument('--timing-proof',action='store_true',help='Recompute recorded R08 timing; no SSH or new experiment')
    p.add_argument('--check',action='store_true',help='Local identity checks only; no SSH or run')
    a=p.parse_args(argv); repo=a.repo.resolve()
    if a.timing_proof:
        if a.check: p.error("Choose --check or --timing-proof")
        return timing_proof(repo)
    root,rvc,lock,v6,co=load(repo)
    say('EVG-JEV | NATIVE QNX 8.0 DEMONSTRATION')
    say('Frozen release v0.9.5-RC1-R | R03 advisor kill/restart | 24 s')
    say('Local source (311 files), build and orchestration identity: PASS')
    if a.check: return 0
    pid=a.keepalive_pid or int(input('Current QNX keepalive PID: ').strip())
    if not 0<pid<=9999999999: raise ValueError('Invalid keepalive PID')
    deployment={'keepalive':f'enabled-external-cpu0-priority1r-pid-{pid}', 'vcpu_ram':'1 vCPU / 1024 MiB'}
    rvc.declared_pid(deployment)
    if input('Confirm VM idle, 1 vCPU / 1024 MiB, keepalive active. Type RUN DEMO: ').strip()!='RUN DEMO': return 2
    private=repo.parent/'private/evidence/native_video_demo'; private.mkdir(parents=True,exist_ok=True)
    guard=private/'.demo-active';guard.mkdir(exist_ok=False)
    folder=private/('DEMO_R03_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+secrets.token_hex(4))
    remote=None; success=False; errors=[]
    try:
        folder.mkdir(exist_ok=False)
        rvc.save(folder/'demo_scope.json',{'scope':'Supplemental video demonstration only; not final RVC-01 campaign', 'deployment_declaration':deployment,'launcher_sha256':sha(Path(__file__)), 'reclaim':False})
        v6.Remote.free_bytes=checked_storage
        rvc.udp_check(v6)
        remote=v6.Remote()
        checked,env=rvc.preflight(remote,v6,root,lock,folder,False,24)
        rvc.save(folder/'baseline_lock.json',checked);rvc.save(folder/'environment.json',env)
        identity=re.search(r'(?m)^\s*(QNX)\s+(8(?:\.\d+)+)\s+(x86_64)\b',env['qnx'])
        if identity is None: raise RuntimeError('Verified QNX identity missing from transcript')
        say('\n=== VERIFIED TARGET ===');say(' '.join(identity.groups()));say('Native binary identity: PASS | Mounted evidence disk: PASS')
        say('Ready to record. Password prompts are finished.')
        if input('Start screen recording, then press ENTER to execute R03 (or type CANCEL): ').strip():
            errors.append('Operator cancelled before launch');return 2
        install_display(rvc,v6)
        success=rvc.execute_job(root,folder,rvc.BY_ID['R03'],v6,co,remote,set(),False,1,deployment)
        show_result(rvc,folder)
        after=rvc.local_lock(root,True)
        post={**after,'remote_binaries':rvc.pin_remote(remote,v6.REMOTE,after['local_binaries'])}
        rvc.save(folder/'postflight.json',{'verified':checked==post,'identities':post})
        if checked!=post: errors.append('Baseline identity changed');success=False
    except (Exception,KeyboardInterrupt) as exc:
        errors.append(f'{type(exc).__name__}: {exc}');success=False
    finally:
        if remote:
            try:remote.close()
            except Exception as exc:errors.append(str(exc));success=False
        if folder.is_dir():
            rvc.save(folder/'demo_result.json',{'result':'PASS' if success and not errors else 'NOT_PASS','errors':errors,'scope':'New R03 demonstration; not the 21-case release campaign'})
        guard.rmdir()
    say('\nDEMONSTRATION VERDICT: '+('PASS' if success and not errors else 'NOT PASS'))
    for error in errors:say(error)
    say('New evidence retained: '+str(folder))
    say('Original RVC-01 remains unchanged. Stop recording now.')
    return 0 if success and not errors else 1

if __name__=='__main__':
    try: raise SystemExit(main())
    except (Exception,KeyboardInterrupt) as exc:
        say(f'DEMO STOPPED: {type(exc).__name__}: {exc}');raise SystemExit(1)
