"""Linux host scheduled smoke, NOT QNX timing evidence. Start advisor and C runtime separately."""
import argparse,pathlib,subprocess,sys,time,os,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--duration',type=int,default=14);p.add_argument('--drop',action='store_true');p.add_argument('--port',type=int,default=49094);a=p.parse_args();d=a.output.resolve();d.mkdir(parents=True,exist_ok=False)
cmd=[sys.executable,'integration/jev_udp_adapter.py','--v2','--mode','adaptive','--session','9401','--port',str(a.port),'--duration-sec',str(a.duration+4),'--log',str(d/'advisor.jsonl')]
if a.drop:cmd+=['--drop-after','180','--recover-after','210']
with (d/'peer.txt').open('w') as peer,(d/'runtime.txt').open('w') as rt:
    proc=subprocess.Popen(cmd,cwd=ROOT,stdout=peer,stderr=subprocess.STDOUT)
    try:
        for _ in range(50):
            if 'LISTEN' in (d/'peer.txt').read_text():break
            if proc.poll() is not None:raise RuntimeError('peer failed')
            time.sleep(.1)
        else:raise RuntimeError('peer readiness timeout')
        res=subprocess.run([str(ROOT/'build/host/evg_qnx_rt_app'),'--duration-sec',str(a.duration),'--mode','diagnostic','--allocation','live','--jev-v2','--jev-host','127.0.0.1','--jev-port',str(a.port),'--jev-session','9401','--drive','1','--uncertainty','3','--batch-log',str(d/'batches.csv')],stdout=rt,stderr=subprocess.STDOUT,cwd=ROOT)
        (d/'status.json').write_text(json.dumps({'runtime_exit':res.returncode,'scope':'host SCHED_OTHER; not QNX timing','drop_receive_indices':[181,210] if a.drop else []},indent=2))
    finally:proc.terminate();proc.wait()
