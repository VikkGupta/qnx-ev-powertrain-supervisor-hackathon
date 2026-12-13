"""POSIX only: separate processes on loopback. Retain failures, no overwrites."""
import sys,subprocess,pathlib,time,secrets,json,socket
ROOT=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path(sys.argv[1]).resolve();out.mkdir(parents=True,exist_ok=False)
exe=ROOT/'build/host/evg_qnx_rt_app'; results={}
def run(name,cmd):
 p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,timeout=25);(out/(name+'.txt')).write_text(p.stdout+p.stderr);results[name]=p.returncode;print(name,p.returncode,flush=True)
 return p.returncode
base=[str(exe),'--duration-sec','4','--mode','diagnostic']
run('fixed',base+['--allocation','fixed','--batch-log',str(out/'fixed.csv')])
for i,(name,mode,drop) in enumerate([('reference','reference',0),('jev','jev',0),('drop','jev',10)]):
 session=secrets.randbits(63) or 1
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as t:t.bind(('127.0.0.1',0));port=t.getsockname()[1]
 with (out/(name+'_server.txt')).open('w') as log:
  server=subprocess.Popen([sys.executable,'integration/jev_udp_adapter.py','--session',str(session),'--port',str(port),'--mode',mode,'--drop-after',str(drop),'--log',str(out/(name+'_advisor.jsonl')),'--duration-sec','8'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
  try:
   deadline=time.monotonic()+3
   while 'LISTEN' not in (out/(name+'_server.txt')).read_text():
    if server.poll() is not None or time.monotonic()>deadline:raise RuntimeError('server not ready')
    time.sleep(.02)
   run(name,base+['--allocation','live','--jev-host','127.0.0.1','--jev-port',str(port),'--jev-session',str(session),'--batch-log',str(out/(name+'.csv'))])
  finally:
   server.terminate();server.wait(timeout=5)
 run(name+'_audit',[sys.executable,'integration/check_live_trace.py',str(out/(name+'.csv')),'--advisor-log',str(out/(name+'_advisor.jsonl')),'--require-live','--expected-batches','400']+(['--require-drop'] if drop else ['--fixed',str(out/'fixed.csv')]))
(out/'status.json').write_text(json.dumps(results,indent=2));print(results)

raise SystemExit(any(results.values()))
