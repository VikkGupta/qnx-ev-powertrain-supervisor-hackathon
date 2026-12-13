"""Linux host live S01-U3 regression with timing trace; not QNX evidence."""
import argparse,pathlib,subprocess,sys,time,json
r=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--port',type=int,default=49095);p.add_argument('--session',type=int,required=True);p.add_argument('--estimator',choices=['v094','v095-retain','v095-adaptive'],default='v094');a=p.parse_args();d=a.output.resolve();d.mkdir(parents=True,exist_ok=False)
with (d/'peer.txt').open('w') as peer,(d/'runtime.txt').open('w') as rt:
 proc=subprocess.Popen([sys.executable,'integration/jev_udp_adapter.py','--v2','--mode','adaptive','--estimator',a.estimator,'--session',str(a.session),'--port',str(a.port),'--duration-sec','30','--log',str(d/'advisor.jsonl')],cwd=r,stdout=peer,stderr=subprocess.STDOUT)
 try:
  for i in range(50):
   if 'LISTEN' in (d/'peer.txt').read_text():break
   if proc.poll() is not None:raise RuntimeError('peer failed')
   time.sleep(.1)
  else:raise RuntimeError('readiness timeout')
  q=subprocess.run([str(r/'build/host/evg_qnx_rt_app'),'--duration-sec','24','--mode','strict','--allocation','live','--jev-v2','--jev-host','127.0.0.1','--jev-port',str(a.port),'--jev-session',str(a.session),'--drive','1','--uncertainty','3','--batch-log',str(d/'batches.csv'),'--timing-log',str(d/'timing.csv'),'--timer','posix'],cwd=r,stdout=rt,stderr=subprocess.STDOUT)
  (d/'status.json').write_text(json.dumps({'runtime_exit':q.returncode,'scope':'host POSIX SCHED_OTHER only'}))
 finally:proc.terminate();proc.wait()
if q.returncode:raise SystemExit(q.returncode)
subprocess.run([sys.executable,str(r/'scripts/check_timing_v095a1.py'),str(d/'timing.csv'),str(d/'batches.csv'),'--expected','2400','--report',str(d/'audit.json')],check=True)
