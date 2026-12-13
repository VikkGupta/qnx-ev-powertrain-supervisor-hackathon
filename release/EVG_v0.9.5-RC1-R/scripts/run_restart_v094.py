"""Kill/restart the HPC process while a Linux host runtime continues.
Same session, fresh estimator, v2 advisory sequence equals observation ID.
Host evidence only; not QNX timing or network authentication.
"""
import argparse,pathlib,subprocess,sys,time,json
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--port',type=int,default=49097);a=p.parse_args();d=a.output.resolve();d.mkdir(parents=True,exist_ok=False)
peers=[];handles=[];events=[]
def start(i):
    fp=(d/f'peer{i}.txt').open('w');handles.append(fp)
    cmd=[sys.executable,'integration/jev_udp_adapter.py','--v2','--mode','adaptive','--session','9402','--port',str(a.port),'--log',str(d/f'advisor{i}.jsonl')]
    proc=subprocess.Popen(cmd,cwd=ROOT,stdout=fp,stderr=subprocess.STDOUT);peers.append(proc)
    for _ in range(50):
        if 'LISTEN' in (d/f'peer{i}.txt').read_text():return proc
        if proc.poll() is not None:raise RuntimeError('peer failed')
        time.sleep(.1)
    raise RuntimeError('peer readiness timeout')
rt=None
try:
    peer=start(1)
    with (d/'runtime.txt').open('w') as fp:
        rt=subprocess.Popen([str(ROOT/'build/host/evg_qnx_rt_app'),'--duration-sec','14','--mode','diagnostic','--allocation','live','--jev-v2','--jev-host','127.0.0.1','--jev-port',str(a.port),'--jev-session','9402','--drive','1','--uncertainty','3','--batch-log',str(d/'batches.csv')],stdout=fp,stderr=subprocess.STDOUT,cwd=ROOT)
        time.sleep(9);peer.kill();peer.wait();events.append({'event':'HPC process killed','monotonic_ns':time.monotonic_ns(),'exit':peer.returncode});time.sleep(1.5);peer=start(2);events.append({'event':'fresh HPC process ready','monotonic_ns':time.monotonic_ns()});rc=rt.wait(timeout=20)
    for peer in peers:
        if peer.poll() is None:peer.terminate();peer.wait()
    with (d/'advisor.jsonl').open('w') as out:
        for i in (1,2):out.write((d/f'advisor{i}.jsonl').read_text())
    (d/'status.json').write_text(json.dumps({'runtime_exit':rc,'scope':'host SCHED_OTHER; not QNX timing','restart_events':events},indent=2))
finally:
    for proc in peers+([rt] if rt else []):
        if proc.poll() is None:proc.kill();proc.wait()
    for fp in handles:fp.close()
