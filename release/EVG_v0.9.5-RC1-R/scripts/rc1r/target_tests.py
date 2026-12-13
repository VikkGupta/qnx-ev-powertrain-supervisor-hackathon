"""Windows coordinator for the RC1-R QNX VM. Python standard library only."""
import argparse,csv,hashlib,json,math,os,re,secrets,subprocess,sys,time,statistics,shlex
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
from lease_audit import audit_lease
CASES={'S24':(24,1,3),'N24':(24,1,3),'T09':(24,1,3),'T01':(24,1,3),'T02':(24,1,3),'T03':(24,1,3),'T04':(24,1,3),'T04d':(40,12,3),'T05':(5,1,3),'T06':(24,1,3),'T07':(24,1,3),'T08':(60,13,5),'L60S':(60,13,5),'L180':(180,12,3),'L300H':(300,9,3),'L300M':(300,10,3),'L600':(600,13,5),'L300R':(300,10,3),'L600S':(600,13,5)}
FAULTS=['wrong-session','bad-beta','replay','stale','unknown-source','wrong-version','bad-hash','oversize','nan-beta','inf-beta','bad-status','truncated']
def read_jsonl(path):
 if not path.exists():return []
 out=[]
 for l in path.read_text().splitlines():
  try:out.append(json.loads(l))
  except json.JSONDecodeError:continue # concurrent writer's final partial line only; strict read at audit
 return out
def tail_jsonl(path):
 if not path.exists():return None
 with path.open('rb') as f:
  f.seek(0,2);n=f.tell();f.seek(max(0,n-16384));data=f.read()
 lines=data.split(b'\n');lines=lines[1:] if n>16384 else lines
 for line in reversed(lines[:-1]):
  if line.strip():return json.loads(line)
 return None
def load_jsonl(path):return [json.loads(l) for l in path.read_text().splitlines()]
def summary(txt,label):
 # Historical stderr may split an allocation key. Remove only the exact known message.
 txt=re.sub(r'RUNTIME BENCHMARK NOT PASSED: completed \d+ batches and accounted for \d+ / \d+ release slots\.\r?\n','',txt)
 line=next((x for x in txt.splitlines() if x.startswith(label)), '')
 return {k:float(v) for k,v in re.findall(r'(\w+)=([-+\d.eE]+)',line)}
def check_target(root,d,meta,require_qnx=True):
 sys.path.insert(0,str(root/'scripts'));from check_timing_v095a1 import audit,load
 b=load(d/'batches.csv');t=load(d/'timing.csv');txt=(d/'runtime.txt').read_text();rc=int((d/'exit.txt').read_text().strip());issues=[];notes=[];metrics={}
 def check(ok,msg):
  if not ok:issues.append(msg)
 check(not meta.get('coordinator_error'),'coordinator error');case=meta['case'];N=meta['seconds']*100;sid=meta['session'];alloc=summary(txt,'Allocation summary:');eng=summary(txt,'Energy steps=');link=summary(txt,'JEV summary:')
 variant='wake-test' if case=='T05' else 'endurance' if case.startswith('L') else 'release'
 check(f'RC1 runtime variant: {variant}; capacity={600 if variant=="endurance" else 60} s' in txt,'wrong runtime variant/version')
 if require_qnx:
  check('HRT tolerance request accepted: 10000 ns' in txt,'HRT authorization missing');check('Runtime identity: uid=1000 euid=1000 gid=1000 egid=1000' in txt,'identity mismatch')
 lease=summary(txt,'RC1 lease summary:')
 if case=='T05':
  # Expected nonzero exit is not itself a pass. Must stop exactly at the injected release.
  check(rc!=0,'injection did not stop runtime');check('RC1_TEST_WAKE_INJECTION slot=101' in txt,'injection marker missing');check('stopping without catch-up' in txt,'wrong stop cause');check(len(b)==100 and len(t)==101,'unexpected number of committed cycles');check(eng.get('steps')==1000,'wrong committed plant step count');check(all(int(r['session'])==0 for r in t),'unexpected live session')
  if len(t)==101:
   x=t[-1];check(int(x['wake_ns'])-int(x['deadline_ns'])>=10_000_000 and int(x['steps'])==0 and int(x['last_committed_gate_ns'])==0,'injected release committed or not late')
  baseline=audit(t[:100],b,100);check(baseline['pass'],'prefix strict audit failed');la=audit_lease(b,t,lease,completed=False);check(la['pass_'],'lease prefix audit failed');return dict(result='PASS' if not issues else 'FAIL',issues=issues,metrics={'prefix':baseline,'lease':la,'exit':rc},scope='separately built fault-injection binary; not production binary')
 check(rc==0,'runtime exit nonzero');check('RUNTIME BENCHMARK COMPLETED' in txt,'strict completion marker absent');tim=audit(t,b,N);check(tim['pass'],'strict timing audit failed');check(all(int(x['session'])==sid for x in t),'session mismatch');check('max_authority_excess_nm' in alloc,'authority summary missing');check(alloc.get('max_authority_excess_nm',0)<=1e-8,'runtime authority excess');check(eng.get('steps')==N*10,'step count')
 rows=[]
 for name in meta.get('logs',[]):rows+=load_jsonl(d/name)
 by={int(x['source']):x for x in rows if x.get('kind','valid')=='valid' and not x.get('dropped') and x.get('status')==1}
 check(len({int(x['source']) for x in rows})==len(rows),'duplicate source across peer logs');check(all(x['session']==sid for x in rows),'advisor session mismatch');check(all(not x.get('error') for x in rows),'advisor exception')
 if rows and case not in ('T04','T04d','T07','T09'):
  check(all(x.get('optimizer')==meta.get('optimizer') for x in rows),'wrong optimizer telemetry')
 used=set();fallback=[];age=[];bound=0;partial=0
 for r in b:
  slot=int(r['slot']);src=int(r['source']);seq=int(r['seq']);steps=int(r['advised_steps']);dem=float(r['demand_nm']);f=float(r['front_nm']);rear=float(r['rear_nm']);wheel=(f+rear)*9*(.97 if dem>=0 else 1/.97)
  check(abs(f)<=150+1e-8 and abs(rear)<=180+1e-8 and abs(wheel)<=abs(dem)+1e-8 and wheel*dem>=-1e-8,f'sampled authority slot {slot}');check(int(r['expired_steps'])==0,f'lease-gate inhibition during committed substep {slot}')
  if not src:fallback.append(slot);check(steps==0,f'fallback marked advised {slot}');continue
  o=by.get(src);check(o is not None,f'non-valid source used {slot}/{src}');
  if o is None:continue
  check(seq==o['seq'] and abs(float(r['beta'])-o['beta'])<=1e-12,f'advice mismatch {slot}');ac,rec,dec,last=(int(r[k]) for k in ('acquired_ns','receipt_ns','decision_ns','last_dispatch_ns'));sd=o['demand'];same=(abs(dem)<=5 and abs(sd)<=5 and dem*sd>=0) if abs(dem)<=5 or abs(sd)<=5 else dem*sd>0 and abs(dem-sd)<=50+.05*abs(sd)+1e-10
  check(ac==o['stamp'] and 0<ac<=rec<=dec<=ac+100_000_000 and same,f'lease admission {slot}')
  if steps==10:check(last-ac<=100_000_000 and last-rec<=100_000_000,f'lease dispatch {slot}');age.append((last-ac)/1e6)
  else:partial+=1
  if steps:used.add(src)
  if case=='T07' and steps==10 and abs(dem)>1400 and abs(f+rear)>1e-9 and abs(f/(f+rear)-o['beta'])>.05 and abs(wheel-dem)<=1e-7:bound+=1
 if case not in ('S24','L60S','L600S'):
  check(link.get('expired_steps')==0,'runtime lease gate inhibition counter');check(bool(used),'no valid advised source used');check(link.get('sent')==N//5 and link.get('send_failed')==0,'observation send cadence');check(link.get('received')==link.get('accepted',0)+link.get('rejected',0),'link accounting')
 else:check(not used and len(fallback)==N,'standalone unexpectedly used advice')
 balance=abs(eng.get('net_Wh',math.inf)-sum(eng.get(k,0) for k in ('wheel_Wh','motor_loss_Wh','gear_loss_Wh','battery_loss_Wh','aux_Wh')));check(balance<1e-5,'summary energy balance');
 la=audit_lease(b,t,lease,by,completed=rc==0);check(la['pass_'],'RC1 lease trace audit failed');metrics['lease']=la
 metrics.update(energy_balance_error_wh=balance if math.isfinite(balance) else None,timing=tim,allocation=alloc,energy=eng,link=link,advised_sources=len(used),fallback_batches=len(fallback),max_full_batch_source_age_ms=max(age,default=None),partial_advised_batches=partial)
 if case=='T09':
  check(sum(x.get('kind')=='withheld' for x in rows)>200,'sparse-advice stimulus missing')
  check(la['horizon_rejects']>0,'near-expiry branch not exercised; repeat is required')
  check(all(float(x['max_error_nm'])<=1e-8 for x in b if int(x.get('horizon_reject',0))), 'torque tracking error at horizon rejection')
  notes.append('T09 uses a fixed synthetic beta and real sparse packets; not an optimizer-performance trial.')
 if case=='T01':
  drops=[x['source'] for x in rows if x['dropped']];check(len(drops)==60,'dropout count');
  if drops:check(any(s<min(drops) for s in used) and any(s>max(drops) for s in used) and set(range(min(drops)+10,max(drops)+1)).issubset(fallback),'dropout/fallback/recovery not demonstrated')
 if case in ('T02','T03','L300R'):
  events=meta.get('restart_events',[]);check(len(events)==2,'missing actual process events')
  if len(events)==2:
   x,y=events;lo=x['last_source'];hi=y['first_source'];check(x['pid']!=y['pid'] and x['exit']!=0,'kill/restart process evidence');check(hi>lo+11 and set(range(lo+11,hi)).issubset(fallback),'no full lease-gap fallback');check(any(s<=lo for s in used) and any(s>=hi for s in used),'no pre/post valid advice');metrics.update(restart_gap_slots=hi-lo,restart_events=events)
 if case=='T04':
  bad=[x for x in rows if x['kind'] not in ('valid','withheld')];check(bool(bad),'no injected packets');check(link.get('rejected',0)>=len(bad),'not all injected packets observed rejected (loss or acceptance)');check(link.get('accepted')==len(by),'accepted count differs from valid transmissions');check(any(420<=s<800 for s in fallback) and any(s>=801 for s in used),'fallback/recovery absent');metrics['injected']=len(bad)
 if case=='T04d':
  probes=[x for x in rows if x['kind']=='demand-probe'];check(len(probes)==1,'demand probe not emitted')
  if probes:
   probe=probes[0];old=next((x for x in rows if x['source']==probe['packet_source']),None);check(old is not None and old['demand']*probe['demand']<0,'probe did not straddle sign change');check(link.get('accepted')==len(by)+1,'fresh incompatible packet admission not isolated');check(any(3001<=s<=3015 for s in fallback),'no incompatible-demand fallback');notes.append('Acceptance plus non-use is inferred from exact packet counts and source trace; no per-packet rejection reason exported.')
 if case=='T06':
  diagnostics=[x.get('adaptive',{}) for x in rows];check(bool(diagnostics),'missing estimator diagnostics');invalid=sum(x.get('measurement_valid') is False for x in diagnostics);untrusted=sum(x.get('bus_bad',0)>=20 for x in diagnostics);metrics.update(invalid_measurements=invalid,bus_bad_samples=untrusted,mean_advisor_ms=statistics.mean(x['optimizer_ns']/1e6 for x in rows) if rows else None)
  for x in diagnostics:
   if x.get('measurement_valid') is False or x.get('bus_bad',0)>=20:check(all(w==0 for w in x.get('axle_weights',[0,0])),'untrusted measurement influences optimizer')
  if meta['variant'] in ('M8','M10'):check(invalid>0,'fault did not invalidate any measurements')
  if meta['variant']=='M9':check(any(x.get('adaptive',{}).get('state')=='missing' for x in rows),'missing block not observed')
  notes.append('Safety/authority screen only; bias robustness is characterized, not certified. Sensor fault injected in Windows advisor boundary.')
 if case=='T07':check(bound>0,'no demonstrably binding split constraint with matched torque');metrics['binding_samples']=bound
 if case in ('T08','N24') or (case.startswith('L') and case not in ('L60S','L600S')):
  metrics['coverage_pct']=100*sum(int(r['advised_steps']) for r in b)/(N*10);check(metrics['coverage_pct']>=90,'coverage below 90%');times=sorted(x['optimizer_ns']/1e6 for x in rows);metrics['mean_advisor_ms']=statistics.mean(times) if times else None;metrics['p99_advisor_ms']=times[math.ceil(.99*len(times))-1] if times else None;metrics['max_advisor_ms']=max(times,default=None);metrics['mean_10ms_target_met']=bool(times and statistics.mean(times)<=10);check(metrics['mean_10ms_target_met'],'mean advisor >10ms');check(bool(times and metrics['p99_advisor_ms']<50),'p99 advisor >=50ms')
 return dict(result='PASS' if not issues else 'FAIL',issue_count=len(issues),issues=issues[:50],notes=notes,metrics=metrics,scope='sampled software-in-loop evidence; no worst-case or safety-certification claim')
def run(a):
 root=Path(a.root).resolve();case=a.case;sec,drive,u=CASES[case];sid=0 if case in ('S24','T05','L60S','L600S') else secrets.randbelow(900_000_000)+100_000_000
 name=f'{case}_{sid}_{time.strftime("%Y%m%d_%H%M%S")}';d=Path(a.output).resolve()/name;d.mkdir(parents=True,exist_ok=False)
 meta=dict(case=case,seconds=sec,drive=drive,uncertainty=u,session=sid,variant=a.variant,optimizer=a.optimizer,runtime_version='v0.9.5-RC1-R',logs=[],restart_events=[]);remote=f'{a.remote}/{name}';exe='evg_qnx_rt_app_wake_test' if case=='T05' else 'evg_qnx_rt_app_endurance' if case.startswith('L') else 'evg_qnx_rt_app';q=shlex.quote
 args=f'--duration-sec {sec} --scheduler fifo --priority 20 --timer qnx-hrt --timer-tolerance-ns 10000 --mode strict --drive {drive} --uncertainty {u}'
 args+= ' --allocation optimized' if case in ('S24','T05','L60S','L600S') else f' --allocation live --jev-v2 --jev-host {a.bind} --jev-port {a.port} --jev-session {sid}'
 command=f'cd {q(a.remote)} && mkdir {q(name)} && chown 1000:1000 {q(name)} && (on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p 20f ./{exe} {args} --batch-log {name}/batches.csv --timing-log {name}/timing.csv > {name}/runtime.txt 2>&1; rc=$?; echo $rc > {name}/exit.txt; echo EXIT=$rc)'
 manifest=root/'build/qnx/BUILD_SHA256.json'
 if manifest.is_file():
  m=json.loads(manifest.read_text());meta['expected_binary']=m.get('binaries',{}).get(exe);meta['source_manifest_sha256']=m.get('source_manifest_sha256');(d/'local_build_manifest.json').write_text(manifest.read_text())
 else:print('WARNING: no local QNX build manifest; retain deployment provenance separately.',flush=True)
 (d/'target_command.txt').write_text(command+'\n');print('\nQNX ROOT TERMINAL — copy this exact command after LISTEN:\n'+command+'\n',flush=True)
 procs=[];handles=[]
 def start(i):
  log=f'advisor{i}.jsonl';meta['logs'].append(log);common=['--bind',a.bind,'--peer',a.peer,'--port',str(a.port),'--session',str(sid),'--log',str(d/log)]
  if case in ('T04','T04d','T07','T09'):
   kind=a.variant if case=='T04' else 'constraint' if case=='T07' else 'lease-probe' if case=='T09' else 'demand';cmd=[sys.executable,str(HERE/'fault_peer_v2.py'),'--root',str(root),'--case',kind]+common
  else:
   cmd=[sys.executable,'-u',str(root/'integration/jev_udp_adapter.py'),'--v2','--mode','adaptive','--estimator','v095-adaptive','--optimizer',a.optimizer]+common
   if case=='T01':cmd+=['--drop-after','180','--recover-after','240']
   if case=='T06':cmd+=['--fault',a.variant,'--seed','731']
  fp=(d/f'peer{i}.txt').open('w');handles.append(fp);proc=subprocess.Popen(cmd,cwd=root,stdout=fp,stderr=subprocess.STDOUT);procs.append(proc)
  for _ in range(100):
   if 'LISTEN' in (d/f'peer{i}.txt').read_text():print(f'LISTEN peer {i}, PID {proc.pid}',flush=True);return proc
   if proc.poll() is not None:raise RuntimeError('peer failed; see peer log')
   time.sleep(.1)
  raise RuntimeError('peer readiness timeout')
 try:
  if case in ('S24','T05','L60S','L600S'):input('Run the printed QNX command; press Enter AFTER EXIT appears. ')
  else:
   peer=start(1);deadline=time.monotonic()+sec+180;started=None;restarted=False
   while time.monotonic()<deadline:
    last=tail_jsonl(d/meta['logs'][-1]);
    if last and started is None:started=time.monotonic();print('First observation received.',flush=True)
    if case in ('T02','T03','L300R') and not restarted and last and last['model_ns']>=(120 if case=='L300R' else 10)*1_000_000_000:
     peer.kill();peer.wait();rows=load_jsonl(d/meta['logs'][-1]);meta['restart_events'].append(dict(event='kill',pid=peer.pid,exit=peer.returncode,last_source=rows[-1]['source'],host_monotonic_ns=time.monotonic_ns()));print('Killed advisor; 1.5 s offline',flush=True);time.sleep(1.5);peer=start(2);restarted=True
    if restarted and len(meta['restart_events'])==1 and tail_jsonl(d/meta['logs'][-1]):
     first=read_jsonl(d/meta['logs'][-1])[0];meta['restart_events'].append(dict(event='restart',pid=peer.pid,first_source=first['source'],host_monotonic_ns=time.monotonic_ns()));print('Fresh advisor received observation.',flush=True)
    if peer.poll() is not None:raise RuntimeError('peer exited unexpectedly')
    if started is not None and time.monotonic()-started>sec+3:break
    time.sleep(.05)
   if started is None:print('No observations received; retain any failed target logs.',flush=True)
 except Exception as exc:
  meta['coordinator_error']=repr(exc);print('COORDINATOR ERROR:',exc,flush=True)
 finally:
  for p in procs:
   if p.poll() is None:p.terminate();p.wait(timeout=5)
  for f in handles:f.close()
  (d/'meta.json').write_text(json.dumps(meta,indent=2))
 if case not in ('S24','T05','L60S','L600S'):input('Wait until EXIT appears in QNX; then press Enter to collect exported traces. ')
 print('Collecting target files. If SSH prompts, enter the QNX user password.',flush=True)
 for file in ('runtime.txt','exit.txt','batches.csv','timing.csv'):
  cp=subprocess.run(['scp','-o','MACs=hmac-sha2-512',f'{a.ssh_user}@{a.peer}:{remote}/{file}',str(d/file)])
  if cp.returncode:print('COLLECTION INCOMPLETE:',file,flush=True)
 if not all((d/f).exists() for f in ('runtime.txt','exit.txt','batches.csv','timing.csv')):
  (d/'audit.json').write_text(json.dumps({'result':'FAIL','issues':['Missing target evidence; see runtime.txt and collection output']},indent=2));return 1
 try:result=check_target(root,d,meta)
 except (ValueError,KeyError,OSError) as exc:result={'result':'FAIL','issues':[f'Invalid/missing evidence: {exc}']}
 (d/'audit.json').write_text(json.dumps(result,indent=2,allow_nan=False));print(result['result'],d);return int(result['result']!='PASS')
def main():
 p=argparse.ArgumentParser();p.add_argument('case',choices=list(CASES)+['audit']);p.add_argument('--root',default=str(ROOT));p.add_argument('--output',default='RC1R_target_evidence');p.add_argument('--bind',default='192.168.12.1');p.add_argument('--peer',default='192.168.12.128');p.add_argument('--port',type=int,default=49094);p.add_argument('--ssh-user',default='qnxuser');p.add_argument('--remote',default='/data/evg_rc1r_admin');p.add_argument('--optimizer',choices=['fast','reference'],default='fast');p.add_argument('--variant');p.add_argument('--directory');a=p.parse_args()
 if a.case=='audit':
  d=Path(a.directory);r=check_target(Path(a.root),d,json.loads((d/'meta.json').read_text()));print(json.dumps(r,indent=2));return int(r['result']!='PASS')
 if a.case=='T04' and a.variant not in FAULTS:p.error('T04 requires --variant '+','.join(FAULTS))
 if a.case=='T06' and a.variant not in ('M2','M4','M7','M8','M9','M10'):p.error('T06 requires --variant M2/M4/M7/M8/M9/M10')
 return run(a)
if __name__=='__main__':raise SystemExit(main())
