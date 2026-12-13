#!/usr/bin/env python3
"""RC1-R QNX campaign runner. Run from Windows. Existing RC1-R source/binaries required.
Install dependency using the same interpreter: python -m pip install paramiko
Passwords are entered interactively, not written to evidence. Never disables strict deadlines.
"""
import stat, argparse, csv, getpass, hashlib, importlib, json, os, re, secrets, shlex, shutil, socket, subprocess, sys, time, traceback, zipfile
from pathlib import Path

HOST='192.168.12.128'; BIND='192.168.12.1'; PORT=49094
REMOTE='/data/evg_rc1r_admin'; USER='qnxuser'
FILES=('runtime.txt','exit.txt','batches.csv','timing.csv')
OLD_T02='T02_428556305_20261211_204407'
STANDALONE={'S24','T05','L60S','L600S'}
FAULTS=('wrong-session','bad-beta','replay','stale','unknown-source','wrong-version','bad-hash','oversize','nan-beta','inf-beta','bad-status','truncated')
MEAS=('M2','M4','M7','M8','M9','M10')

def plan():
    return [('T05',None,'fast'),('T01',None,'fast'),('T07',None,'fast'),('N24',None,'reference')]+[('T04',v,'fast') for v in FAULTS]+[('T04d',None,'fast')]+[('T06',v,'fast') for v in MEAS]+[('T08',None,'fast')]*3+[(c,None,'fast') for c in ('L60S','L180','L300H','L300M','L300R','L600S','L600')]

def save(p,obj):
    p.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def unique(case,sid):return f'{case}_{sid}_{time.strftime("%Y%m%d_%H%M%S")}_{secrets.token_hex(3)}'

def read_last(p):
    if not p.exists():return None
    with p.open('rb') as f:
        f.seek(0,2);n=f.tell();f.seek(max(0,n-65536));data=f.read()
    lines=data.split(b'\n');lines=lines[1:] if n>65536 else lines
    for line in reversed(lines[:-1]):
        if line.strip():return json.loads(line)
    return None

class Remote:
    def __init__(self):
        import paramiko
        self.client=paramiko.SSHClient();self.client.load_system_host_keys()
        kh=Path.home()/'.ssh'/'known_hosts'
        if kh.is_file():self.client.load_host_keys(str(kh))
        # Never silently trust a new SSH host key or disable verification.
        self.client.set_missing_host_key_policy(paramiko.RejectPolicy())
        pw=getpass.getpass('QNX qnxuser SSH password: ')
        try:self.client.connect(HOST,username=USER,password=pw,look_for_keys=False,allow_agent=False,timeout=15,auth_timeout=20,banner_timeout=20,transport_factory=lambda *args,**kw: self.transport(paramiko,*args,**kw))
        finally:del pw
        self.ch=self.client.invoke_shell(width=240,height=40);self.buf='';self.sftp=None
        try:
            time.sleep(.4);self.drain();self.ch.sendall('su -\n')
            end=time.monotonic()+15;prompt=False
            while time.monotonic()<end:
                self.drain()
                if re.search(r'password\s*:',self.buf,re.I):prompt=True;break
                if re.search(r'(?:^|\n)#\s*$',self.buf):break
                time.sleep(.1)
            if prompt:
                pw=getpass.getpass('QNX root (su) password: ')
                try:self.ch.sendall(pw+'\n')
                finally:del pw
                time.sleep(.5)
            out,rc=self.command('id',20)
            if rc or not re.search(r'uid=0(?:\(root\))?\b',out):raise RuntimeError('SSH su did not obtain UID 0; no tests launched. Use existing QNX console if su is restricted.')
            self.sftp=self.client.open_sftp()
        except BaseException:
            self.close();raise
    @staticmethod
    def transport(paramiko,*args,**kw):
        t=paramiko.Transport(*args,**kw);t.get_security_options().digests=('hmac-sha2-512',);return t
    def drain(self):
        while self.ch.recv_ready():
            b=self.ch.recv(65536)
            if not b:break
            self.buf+=b.decode('utf-8','replace').replace('\r','')
        if self.ch.closed:raise ConnectionError('QNX root shell closed')
    def launch(self,cmd):
        self.drain();self.buf='';tag='RC1R_DONE_'+secrets.token_hex(12)
        # A marker on its own line is required; shell command echo is not completion.
        self.ch.sendall(f'( {cmd} ); rc=$?; printf "\\n{tag}:%s\\n" "$rc"\n')
        return tag
    def poll(self,tag):
        self.drain();m=re.search(r'(?m)^'+re.escape(tag)+r':(\d+)\s*$',self.buf)
        return (self.buf,int(m.group(1))) if m else None
    def command(self,cmd,timeout):
        tag=self.launch(cmd);end=time.monotonic()+timeout
        while time.monotonic()<end:
            done=self.poll(tag)
            if done:return done
            time.sleep(.1)
        raise TimeoutError('No QNX completion marker; stop campaign, check VM console before another run')
    def free_bytes(self):
        # POSIX df output: available blocks in 1024-byte units. Refuse ambiguous output.
        for cmd in (f'df -kP {REMOTE}', f'df -k {REMOTE}'):
            out,rc=self.command(cmd,20)
            if rc==0:
                value=parse_df_k(out)
                if value is not None:return value,out
        raise RuntimeError('Cannot establish QNX free space from df -k. Check df -k /data manually before resuming.')
    def collect(self,remote,d):
        errors=[]
        for f in FILES:
            part=d/(f+'.part')
            try:
                before=self.sftp.stat(remote+'/'+f).st_size
                self.sftp.get(remote+'/'+f,str(part))
                after=self.sftp.stat(remote+'/'+f).st_size
                if before!=after or part.stat().st_size!=after or after==0:
                    raise IOError(f'Incomplete/empty evidence: remote={after}, local={part.stat().st_size}')
                part.replace(d/f)
            except Exception as exc:errors.append(f'{f}: {exc}')
        return errors
    def archive_trace(self, parent, name, local, existing=False):
        """Copy and verify all known regular trace files before any removal.
        Existing incomplete evidence is intentionally retained byte-for-byte, even if empty.
        No directory recursion, no wildcards, no binary or source deletion.
        """
        if parent not in (REMOTE, '/data/evg_a1_admin') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',name):
            raise ValueError('Unsafe archive path')
        path=parent+'/'+name
        if not stat.S_ISDIR(self.sftp.lstat(path).st_mode):raise ValueError('Not a real trace directory')
        local.mkdir(parents=True,exist_ok=True)
        entries={a.filename:a for a in self.sftp.listdir_attr(path)}
        found=[f for f in FILES if f in entries]
        if not found:return 0
        if not existing and len(found)!=len(FILES):raise IOError('New trace set incomplete; retaining remote copy')
        manifest={}
        for f in found:
            rp=path+'/'+f; attrs=self.sftp.lstat(rp)
            if not stat.S_ISREG(attrs.st_mode):raise IOError('Refusing non-regular trace '+rp)
            dest=local/f
            if existing:
                if dest.exists():raise IOError('Refusing archive overwrite '+str(dest))
                tmp=local/(f+'.archive_part');self.sftp.get(rp,str(tmp));tmp.replace(dest)
            if not dest.is_file():raise IOError('Local copy missing '+str(dest))
            h=hashlib.sha256()
            with self.sftp.open(rp,'rb') as rf:
                for block in iter(lambda:rf.read(1024*1024),b''):h.update(block)
            after=self.sftp.lstat(rp)
            if attrs.st_size!=after.st_size or dest.stat().st_size!=after.st_size or sha(dest)!=h.hexdigest():
                raise IOError('Trace byte verification failed '+rp)
            with dest.open('rb+') as fp:os.fsync(fp.fileno())
            manifest[f]={'bytes':after.st_size,'sha256':h.hexdigest()}
        save(local/'target_archive_manifest.json',{'remote_directory':path,'files':manifest,'incomplete_original_allowed':existing,'status':'verified_before_removal'})
        with (local/'target_archive_manifest.json').open('rb+') as fp:os.fsync(fp.fileno())
        # Never delete an unverified file; check every file first, then remove exact paths.
        paths=[path+'/'+f for f in found]
        out,rc=self.command('rm '+ ' '.join(shlex.quote(x) for x in paths),30)
        if rc:raise RuntimeError('Trace removal failed; verified local copies retained: '+out)
        remaining={a.filename for a in self.sftp.listdir_attr(path)}
        if remaining.intersection(found):raise RuntimeError('Remote trace removal incomplete; verified local copies retained')
        return sum(x['bytes'] for x in manifest.values())
    def reclaim_old(self,out):
        total=0
        for parent in (REMOTE,'/data/evg_a1_admin'):
            for entry in self.sftp.listdir_attr(parent):
                if not stat.S_ISDIR(entry.st_mode) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',entry.filename):continue
                # Identify run directories by a batch/timing/runtime trace, not just exit.txt.
                names={a.filename for a in self.sftp.listdir_attr(parent+'/'+entry.filename)}
                if not names.intersection(('batches.csv','timing.csv','runtime.txt')):continue
                local=out/'reclaimed_target_evidence'/parent.rsplit('/',1)[1]/entry.filename
                size=self.archive_trace(parent,entry.filename,local,existing=True);total+=size
                print(f'  Archived and reclaimed {parent}/{entry.filename}: {size} bytes',flush=True)
        return total
    def close(self):
        if getattr(self,'sftp',None):self.sftp.close()
        if getattr(self,'ch',None):self.ch.close()
        self.client.close()

def parse_df_k(out):
    # Standard POSIX df -kP: filesystem total used available capacity mount.
    # Ignore shell echo, completion marker, and header; only accept one candidate.
    matches=[]
    for line in out.splitlines():
        m=re.match(r'^\s*(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+%\s+\S+\s*$',line)
        if m:matches.append(int(m.group(4))*1024)
    return matches[0] if len(matches)==1 else None

def required_bytes(seconds):
    # V5: for L180 only, use 550 bytes/cycle + 4 MiB fixed reserve.
    # Archived campaign empirical bound: max(batch row)+max(timing row)+LFs
    # <= 453 bytes across inspected paired CSV sets. Not a formal upper bound.
    # Preserve the V4 budget for every other case/duration.
    reserve_mib = 4 if seconds > 60 else 8
    return seconds*100*(550 if seconds == 180 else 700)+reserve_mib*1024*1024

def exit_issue(d,marker):
    try:
        raw=(d/'exit.txt').read_text().strip()
        if not re.fullmatch(r'\d+',raw):return 'Missing or invalid exit.txt contents'
        if int(raw)!=marker:return 'Remote exit marker and exit.txt disagree'
    except (OSError,ValueError) as e:return f'Cannot read exit.txt: {e}'
    return None

def audit(co,root,d,meta):
    if not all((d/f).is_file() for f in FILES):return {'result':'FAIL','issues':['Missing target evidence']}
    try:
        r=co.check_target(root,d,meta)
        if 'requested_priority' in meta:
            txt=(d/'runtime.txt').read_text()
            expected=f"Scheduler: SCHED_FIFO, priority: {meta['requested_priority']}"
            if expected not in txt.splitlines():
                r['result']='FAIL';r.setdefault('issues',[]).append('Requested FIFO priority not confirmed in runtime report')
        # Existing auditor gives this misleading extra message on incomplete standalone runs.
        # Do not change FAIL status or remove the strict timing/count failures.
        if meta['case'] in STANDALONE and r.get('result')=='FAIL':
            with (d/'batches.csv').open(newline='') as f:rows=list(csv.DictReader(f))
            if all(int(x['source'])==0 and int(x['advised_steps'])==0 for x in rows):
                if 'standalone unexpectedly used advice' in r.get('issues',[]):
                    r['issues'].remove('standalone unexpectedly used advice');r.setdefault('notes',[]).append('Incomplete standalone run: no observed advice use. Original auditor conflated incomplete length with advice use; FAIL retained.')
        # T02 recovery and T01 dropout should preserve feasible torque in S01.
        if meta['case'] in ('T02','T03','T01','T09'):
            a=r.get('metrics',{}).get('allocation',{})
            if a.get('shortfall_steps')!=0:r['result']='FAIL';r.setdefault('issues',[]).append('S01 fault run: nonzero or missing torque shortfall counter')
        return r
    except Exception as exc:return {'result':'FAIL','issues':[f'Audit exception: {exc}'],'traceback':traceback.format_exc()}

def make_command(case,sec,drive,u,sid,name,priority=20):
    if priority not in (20,22):raise ValueError("Only baseline priority 20 or experimental priority 22 supported")
    exe='evg_qnx_rt_app_wake_test' if case=='T05' else 'evg_qnx_rt_app_endurance' if case.startswith('L') else 'evg_qnx_rt_app'
    args=f'--duration-sec {sec} --scheduler fifo --priority {priority} --timer qnx-hrt --timer-tolerance-ns 10000 --mode strict --drive {drive} --uncertainty {u}'
    args+= ' --allocation optimized' if case in STANDALONE else f' --allocation live --jev-v2 --jev-host {BIND} --jev-port {PORT} --jev-session {sid}'
    return exe,f'cd {REMOTE} && mkdir {name} && chown 1000:1000 {name} && (on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p {priority}f ./{exe} {args} --batch-log {name}/batches.csv --timing-log {name}/timing.csv > {name}/runtime.txt 2>&1; rc=$?; echo $rc > {name}/exit.txt; echo EXIT=$rc; exit $rc)'

def run_one(co,root,out,remote,case,variant,opt,priority=20):
    sec,drive,u=co.CASES[case];sid=0 if case in STANDALONE else secrets.randbelow(900_000_000)+100_000_000
    name=unique(case,sid);d=out/name;d.mkdir();exe,command=make_command(case,sec,drive,u,sid,name,priority)
    meta=dict(case=case,seconds=sec,drive=drive,uncertainty=u,session=sid,variant=variant,optimizer=opt,runtime_version='v0.9.5-RC1-R',logs=[],restart_events=[],runner='remaining-v6-priority',requested_priority=priority)
    manifest=root/'build/qnx/BUILD_SHA256.json';m=json.loads(manifest.read_text());meta['expected_binary']=m.get('binaries',{}).get(exe);meta['source_manifest_sha256']=m.get('source_manifest_sha256');shutil.copy2(manifest,d/'local_build_manifest.json');(d/'target_command.txt').write_text(command+'\n');save(d/'meta.json',meta)
    procs=[];handles=[];tag=None;done=None;fatal=False
    def start(i):
        log=f'advisor{i}.jsonl';meta['logs'].append(log)
        common=['--bind',BIND,'--peer',HOST,'--port',str(PORT),'--session',str(sid),'--log',str(d/log)]
        if case in ('T04','T04d','T07','T09'):
            kind=variant if case=='T04' else {'T04d':'demand','T07':'constraint','T09':'lease-probe'}[case]
            cmd=[sys.executable,'-u',str(root/'scripts/rc1r/fault_peer_v2.py'),'--root',str(root),'--case',kind]+common
        else:
            cmd=[sys.executable,'-u',str(root/'integration/jev_udp_adapter.py'),'--v2','--mode','adaptive','--estimator','v095-adaptive','--optimizer',opt]+common
            if case=='T01':cmd+=['--drop-after','180','--recover-after','240']
            if case=='T06':cmd+=['--fault',variant,'--seed','731']
        fp=(d/f'peer{i}.txt').open('w');handles.append(fp);p=subprocess.Popen(cmd,cwd=root,stdout=fp,stderr=subprocess.STDOUT);procs.append(p)
        for _ in range(150):
            if 'LISTEN' in (d/f'peer{i}.txt').read_text(errors='replace'):print(f'  LISTEN PID {p.pid}',flush=True);return p
            if p.poll() is not None:raise RuntimeError('Advisor failed to start; inspect peer log')
            time.sleep(.1)
        raise RuntimeError('Advisor readiness timeout')
    try:
        p=None if case in STANDALONE else start(1)
        tag=remote.launch(command);launched=time.monotonic();end=launched+sec+90;next_progress=launched+30;restarted=False
        while time.monotonic()<end:
            done=remote.poll(tag)
            if done:break
            if time.monotonic()>=next_progress:
                print(f'  Running: {time.monotonic()-launched:.0f} s wall time / {sec} s requested model duration',flush=True);next_progress+=30
            if p is not None:
                last=read_last(d/meta['logs'][-1])
                if case in ('T02','T03','L300R') and not restarted and last and last['model_ns']>=(120 if case=='L300R' else 10)*1_000_000_000:
                    p.kill();p.wait(timeout=10);rows=co.load_jsonl(d/meta['logs'][-1]);meta['restart_events'].append(dict(event='kill',pid=p.pid,exit=p.returncode,last_source=rows[-1]['source'],host_monotonic_ns=time.monotonic_ns()));save(d/'meta.json',meta);print('  Advisor killed; 1.5 s offline',flush=True)
                    until=time.monotonic()+1.5
                    while time.monotonic()<until:
                        done=remote.poll(tag)
                        if done:break
                        time.sleep(.05)
                    if done:break
                    p=start(2);restarted=True
                if restarted and len(meta['restart_events'])==1 and read_last(d/meta['logs'][-1]):
                    first=co.read_jsonl(d/meta['logs'][-1])[0];meta['restart_events'].append(dict(event='restart',pid=p.pid,first_source=first['source'],host_monotonic_ns=time.monotonic_ns()));save(d/'meta.json',meta);print('  Fresh advisor observation received',flush=True)
                if p.poll() is not None:raise RuntimeError('Advisor exited unexpectedly')
            time.sleep(.05)
        if not done:raise TimeoutError('Target completion not confirmed')
    except (Exception,KeyboardInterrupt) as exc:
        meta['coordinator_error']=repr(exc);print('  Coordinator:',exc,flush=True)
        if tag and not done:
            # Never launch another test while previous target may still be running.
            try:
                until=time.monotonic()+sec+30
                while time.monotonic()<until:
                    done=remote.poll(tag)
                    if done:break
                    time.sleep(.25)
            except Exception:pass
        fatal=not bool(done) or isinstance(exc,KeyboardInterrupt)
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        for fp in handles:fp.close()
        save(d/'meta.json',meta)
    if done:
        (d/'ssh_console.txt').write_text(done[0],encoding='utf-8');meta['remote_shell_exit']=done[1]
        errs=remote.collect(REMOTE+'/'+name,d)
        if errs:meta['collection_errors']=errs
        issue=exit_issue(d,done[1])
        if issue:meta['coordinator_error']=issue
        # Any incomplete trace or inconsistent exit status is infrastructure failure.
        # Do not continue accumulating evidence on a potentially full filesystem.
        if errs or issue:fatal=True
    elif tag:fatal=True
    save(d/'meta.json',meta);r=audit(co,root,d,meta)
    if meta.get('collection_errors') or meta.get('coordinator_error'):r['result']='FAIL';r.setdefault('issues',[]).append('Coordinator or collection error; inspect meta.json')
    save(d/'audit.json',r);return d,r,fatal

def recover_t02(co,root,out,remote):
    src=root/'RC1R_target_evidence'/OLD_T02
    if not (src/'meta.json').is_file():return None
    d=out/OLD_T02;shutil.copytree(src,d);meta=json.loads((d/'meta.json').read_text())
    errs=remote.collect(REMOTE+'/'+OLD_T02,d)
    if errs:meta['collection_errors']=errs
    save(d/'meta.json',meta);r=audit(co,root,d,meta)
    if errs:r['result']='FAIL';r.setdefault('issues',[]).extend(errs)
    save(d/'audit.json',r);return d,r

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',default=r'C:\QNX\EVG_v0.9.5-RC1-R');p.add_argument('--list',action='store_true');p.add_argument('--short-only',action='store_true');p.add_argument('--only',nargs='+',help='Only specified case IDs, e.g. --only T05 T01 L180');p.add_argument('--repeat-restart',action='store_true');p.add_argument('--stop-on-fail',action='store_true');p.add_argument('--start-at',type=int,default=1,help='Resume from original 1-based plan index (e.g. 11)');p.add_argument('--variant',help='Filter an --only T04 or T06 run to one variant');p.add_argument('--reclaim-evidence',action='store_true',help='Archive existing known traces from both admin directories and remove verified copies; also reclaim newly collected complete traces');p.add_argument('--cleanup-only',action='store_true',help='Only archive/reclaim old traces; requires --reclaim-evidence');p.add_argument('--priority',type=int,choices=(20,22),default=20,help='FIFO priority; 22 is an experimental deployment setting');a=p.parse_args()
    if a.cleanup_only and not a.reclaim_evidence:p.error('--cleanup-only requires --reclaim-evidence')
    root=Path(a.root).resolve();sys.path.insert(0,str(root/'scripts/rc1r'));co=importlib.import_module('target_tests');jobs=plan()
    if a.repeat_restart:jobs.insert(0,('T02',None,'fast'))
    if a.short_only:jobs=[j for j in jobs if not j[0].startswith('L')]
    if a.only:
        unknown=set(a.only)-set(co.CASES)
        if unknown:p.error(f'Unknown cases: {unknown}')
        jobs=[j for j in jobs if j[0] in a.only]
        for c in a.only:
            if not any(j[0]==c for j in jobs):
                if c=='T04':jobs.extend((c,v,'fast') for v in FAULTS)
                elif c=='T06':jobs.extend((c,v,'fast') for v in MEAS)
                else:jobs.append((c,None,'fast'))
    if a.start_at<1 or a.start_at>len(plan()):p.error('--start-at outside original plan')
    if a.start_at!=1:
        if a.only or a.short_only or a.repeat_restart or a.variant:p.error('--start-at uses the original full-plan numbering; do not combine with filters')
        jobs=jobs[a.start_at-1:]
    if a.variant:
        if not a.only:p.error('--variant requires --only')
        jobs=[j for j in jobs if j[1]==a.variant]
        if not jobs:p.error('No matching variant')
    print(f'Requested EVG FIFO priority: {a.priority}')
    print(f'{len(jobs)} planned new runs; {sum(co.CASES[c][0] for c,_,_ in jobs)} seconds requested runtime, plus setup and transfer.')
    for i,(c,v,o) in enumerate(jobs,a.start_at):print(f'{i:02} {c:6} {v or "-":16} {o:9} {co.CASES[c][0]} s')
    if a.list:return 0
    if a.cleanup_only:jobs=[]
    if not (root/'build/qnx/BUILD_SHA256.json').is_file():raise SystemExit('Missing native build manifest. Build and deploy RC1-R first.')
    for exe in ('evg_qnx_rt_app','evg_qnx_rt_app_endurance','evg_qnx_rt_app_wake_test'):
        if not (root/'build/qnx'/exe).is_file():raise SystemExit('Missing local native binary '+exe)
    # Detect an old advisor occupying UDP port before root authentication.
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        sock.bind((BIND,PORT))
    try:import paramiko
    except ImportError:raise SystemExit('Install dependency: python -m pip install paramiko (use same Python as this runner)')
    if input('Run against your existing QNX VM? Close old advisors first. Type YES: ').strip().upper()!='YES':return 2
    if a.reclaim_evidence and input('Archive and REMOVE verified target trace files only (both admin folders)? Ensure no target runs active. Type ARCHIVE: ').strip().upper()!='ARCHIVE':return 2
    out=root/'RC1R_campaigns'/('campaign_'+time.strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3));out.mkdir(parents=True);records=[];remote=None;new_completed=0
    def record(d,r):
        m=json.loads((d/'meta.json').read_text());row=dict(folder=d.name,case=m['case'],variant=m.get('variant'),optimizer=m.get('optimizer'),requested_priority=m.get('requested_priority'),result=r['result'],issues=r.get('issues',[]));records.append(row);save(out/'campaign_summary.json',{'planned_new_runs':len(jobs),'records':records});print(f'  {row["result"]} {d.name}: {"; ".join(row["issues"][:3])}',flush=True)
    try:
        remote=Remote()
        # Confirm actual remote bytes, not just staging copy identity.
        for exe in ('evg_qnx_rt_app','evg_qnx_rt_app_endurance','evg_qnx_rt_app_wake_test'):
            tmp=out/('verify_'+exe);remote.sftp.get(REMOTE+'/'+exe,str(tmp));same=sha(tmp)==sha(root/'build/qnx'/exe);tmp.unlink()
            if not same:raise RuntimeError('Remote binary differs from local build: '+exe)
        print('Remote binary SHA-256 matches all three local native binaries.',flush=True)
        if not a.cleanup_only and not a.only and a.start_at==1:
            old=recover_t02(co,root,out,remote)
            if old:record(*old)
            if (not old or old[1]['result']!='PASS') and not a.repeat_restart:
                jobs.insert(0,('T02',None,'fast'));print('Prior T02 audit unavailable/failed; one explicit new T02 run added. Old evidence retained.',flush=True)
        if a.reclaim_evidence:
            reclaimed=remote.reclaim_old(out);available,_=remote.free_bytes();print(f'Archived {reclaimed/1048576:.2f} MiB of old traces; free space now {available/1048576:.2f} MiB',flush=True)
        for i,(c,v,o) in enumerate(jobs,1):
            available,df_text=remote.free_bytes();needed=required_bytes(co.CASES[c][0])
            with (out/'storage_checks.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(dict(case=c,variant=v,available_bytes=available,required_bytes=needed,bytes_per_cycle=550 if co.CASES[c][0]==180 else 700,fixed_reserve_bytes=(4 if co.CASES[c][0]>60 else 8)*1024*1024,budget_policy='v5-empirical-l180-only',df=df_text))+'\n')
            if available<needed:raise RuntimeError(f'Insufficient target free space before {c} {v or ""}: {available/1048576:.1f} MiB available, {needed/1048576:.1f} MiB required. Preserve evidence and free/expand storage before resuming.')
            print(f'\n[{i}/{len(jobs)}] {c} {v or ""} {o} | target free {available/1048576:.1f} MiB',flush=True);d,r,fatal=run_one(co,root,out,remote,c,v,o,a.priority);record(d,r);new_completed+=1
            if a.reclaim_evidence and not fatal:
                reclaimed=remote.archive_trace(REMOTE,d.name,d);print(f'  Verified and reclaimed {reclaimed} bytes of target traces',flush=True)
            if fatal or (a.stop_on_fail and r['result']!='PASS'):print('Campaign stopped; inspect evidence before resuming.',flush=True);break
    except (Exception,KeyboardInterrupt) as exc:
        save(out/'campaign_error.json',{'error':repr(exc),'traceback':traceback.format_exc()});print('CAMPAIGN ERROR:',exc,flush=True)
    finally:
        if remote:remote.close()
        save(out/'campaign_summary.json',{'planned_new_runs':len(jobs),'new_runs_recorded':new_completed,'records':records,'start_at_original_plan_index':a.start_at,'requested_priority':a.priority,'note':'No automatic retries of failed new tests. Incomplete runs retained. Timing acceptance remains per-run. Prior campaign remains separate.'})
        with (out/'campaign_summary.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(['case','variant','optimizer','requested_priority','folder','result','issues']);w.writerows((r['case'],r['variant'],r['optimizer'],r.get('requested_priority'),r['folder'],r['result'],'; '.join(r['issues'])) for r in records)
        archive=shutil.make_archive(str(out),'zip',root_dir=out.parent,base_dir=out.name);print('\nEvidence ZIP:',archive,flush=True)
    return 0 if new_completed==len(jobs) and all(r['result']=='PASS' for r in records) and not (out/'campaign_error.json').exists() else 1
if __name__=='__main__':raise SystemExit(main())
