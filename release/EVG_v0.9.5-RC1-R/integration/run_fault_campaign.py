"""POSIX lab loopback tests: no peer and bounded malformed/replay burst peer."""
import sys,subprocess,pathlib,time,secrets,json,socket,re
ROOT=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=False)
exe=ROOT/'build/host/evg_qnx_rt_app';results={}
for mode in ['no_peer','replay']:
 session=secrets.randbits(63) or 1
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as t:t.bind(('127.0.0.1',0));port=t.getsockname()[1]
 server=None
 if mode=='replay':
  with (out/'peer.txt').open('w') as log:server=subprocess.Popen([sys.executable,'integration/fault_peer.py','--session',str(session),'--port',str(port),'--log',str(out/'fault.jsonl')],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
  end=time.monotonic()+3
  while 'LISTEN' not in (out/'peer.txt').read_text():
   if server.poll() is not None or time.monotonic()>end:raise RuntimeError('fault peer startup')
   time.sleep(.02)
 try:
  p=subprocess.run([str(exe),'--duration-sec','2','--mode','diagnostic','--allocation','live','--jev-host','127.0.0.1','--jev-port',str(port),'--jev-session',str(session),'--batch-log',str(out/(mode+'.csv'))],cwd=ROOT,capture_output=True,text=True,timeout=10);(out/(mode+'.txt')).write_text(p.stdout+p.stderr)
 finally:
  if server:server.terminate();server.wait(timeout=5)
 line=re.search(r'JEV summary: (.*)',p.stdout);counts={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line.group(1))} if line else {}
 check=subprocess.run([sys.executable,'integration/check_live_trace.py',str(out/(mode+'.csv'))]+(['--require-live','--require-drop'] if mode=='replay' else []),cwd=ROOT,capture_output=True,text=True);(out/(mode+'_audit.json')).write_text(check.stdout+check.stderr)
 summary=json.loads(check.stdout)['summary'];functional=check.returncode==0 and (counts.get('accepted')==1 and counts.get('rejected',0)>0 and counts.get('budget_hits',0)>0 if mode=='replay' else counts.get('accepted')==0 and summary['advised_steps']==0)
 results[mode]=dict(runtime_exit=p.returncode,trace_exit=check.returncode,functional_pass=functional,counts=counts,summary=summary)
print(json.dumps(results,indent=2));(out/'status.json').write_text(json.dumps(results,indent=2));raise SystemExit(not all(x['functional_pass'] and x['runtime_exit']==0 for x in results.values()))
