"""Linux POSIX loopback only; actual process kill/restart; not QNX acceptance."""
import argparse,json,subprocess,sys,time,secrets
from pathlib import Path
from target_tests import check_target,tail_jsonl,load_jsonl,CASES,ROOT

def run(case,d):
 sec,drive,u=CASES[case];d.mkdir(parents=True,exist_ok=False)
 sid=0 if case in ('T05','S24') else secrets.randbelow(900_000_000)+100_000_000
 port=49196;meta=dict(case=case,seconds=sec,drive=drive,uncertainty=u,session=sid,optimizer='fast',logs=[],restart_events=[],scope='Linux POSIX SCHED_OTHER loopback')
 peers=[];files=[]
 def peer_start(i):
  log=f'advisor{i}.jsonl';meta['logs'].append(log)
  f=(d/f'peer{i}.txt').open('w');files.append(f)
  cmd=[sys.executable,'-u',str(ROOT/'integration/jev_udp_adapter.py'),'--v2','--mode','adaptive','--estimator','v095-adaptive','--optimizer','fast','--port',str(port),'--session',str(sid),'--log',str(d/log)]
  if case=='T09':cmd=[sys.executable,'-u',str(ROOT/'scripts/rc1r/fault_peer_v2.py'),'--root',str(ROOT),'--bind','127.0.0.1','--peer','127.0.0.1','--port',str(port),'--session',str(sid),'--case','lease-probe','--log',str(d/log)]
  if case=='T01':cmd+=['--drop-after','180','--recover-after','240']
  p=subprocess.Popen(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT);peers.append(p)
  for _ in range(100):
   if 'LISTEN' in (d/f'peer{i}.txt').read_text():return p
   if p.poll() is not None:raise RuntimeError('peer failed')
   time.sleep(.025)
  raise RuntimeError('peer readiness timeout')
 rt=None
 try:
  p=peer_start(1) if sid else None
  exe=ROOT/'build/host'/('evg_qnx_rt_app_wake_test' if case=='T05' else 'evg_qnx_rt_app')
  cmd=[str(exe),'--duration-sec',str(sec),'--timer','posix','--mode','strict','--drive',str(drive),'--uncertainty',str(u),'--batch-log',str(d/'batches.csv'),'--timing-log',str(d/'timing.csv')]
  cmd+=['--allocation','live','--jev-v2','--jev-host','127.0.0.1','--jev-port',str(port),'--jev-session',str(sid)] if sid else ['--allocation','optimized']
  with (d/'runtime.txt').open('w') as f:
   rt=subprocess.Popen(cmd,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT);limit=time.monotonic()+sec+15
   restarted=False
   while rt.poll() is None:
    if time.monotonic()>limit:raise RuntimeError('runtime timeout')
    if case=='T02':
     last=tail_jsonl(d/meta['logs'][-1])
     if not restarted and last and last['model_ns']>=10_000_000_000:
      p.kill();p.wait();last=load_jsonl(d/meta['logs'][-1])[-1];meta['restart_events'].append(dict(event='kill',pid=p.pid,exit=p.returncode,last_source=last['source'],host_monotonic_ns=time.monotonic_ns()));time.sleep(1.5);p=peer_start(2);restarted=True
     if restarted and len(meta['restart_events'])==1 and last and tail_jsonl(d/meta['logs'][-1]):
      first=load_jsonl(d/meta['logs'][-1])[0];meta['restart_events'].append(dict(event='restart',pid=p.pid,first_source=first['source'],host_monotonic_ns=time.monotonic_ns()))
    time.sleep(.025)
   (d/'exit.txt').write_text(str(rt.returncode)+'\n')
 except Exception as e:meta['coordinator_error']=repr(e)
 finally:
  if rt and rt.poll() is None:rt.kill();rt.wait()
  for p in peers:
   if p.poll() is None:p.terminate();p.wait(timeout=5)
  for f in files:f.close()
  (d/'meta.json').write_text(json.dumps(meta,indent=2))
 try:r=check_target(ROOT,d,meta,require_qnx=False)
 except Exception as e:r=dict(result='FAIL',issues=[repr(e)])
 r['scope']='Linux POSIX SCHED_OTHER loopback; not QNX target acceptance';(d/'audit.json').write_text(json.dumps(r,indent=2));print(case,r['result'],r.get('issues'),flush=True)
 return r['result']=='PASS'
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('cases',nargs='+',choices=['T01','T02','T05','S24','N24','T09']);a=p.parse_args();a.output.mkdir(exist_ok=False,parents=True);out=[run(c,a.output.resolve()/c) for c in a.cases];sys.exit(not all(out))
