"""Actual POSIX execution and UDP interruption; native process kill is a separate exercise."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from audit import audit

def main():
    if os.name!='posix': raise RuntimeError('POSIX host required')
    with tempfile.TemporaryDirectory() as d:
        out=Path(d)/'bin'
        subprocess.run([sys.executable,'-B',str(ROOT/'tools/build.py'),'--host','--out',str(out)],check=True)
        subprocess.run([str(out/'hello')],check=True)
        subprocess.run([str(out/'periodic')],check=True)
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        if port<1024: raise RuntimeError('invalid test port')
        for mode,cycles,limit,slot in [('nominal',100,60,None),('recovery',130,60,None),('late',100,100,20)]:
            path=Path(d)/f'{mode}.csv'
            cmd=[str(out/'supervisor'),str(path),'--cycles',str(cycles),'--limit',str(limit),'--port',str(port)]
            if slot: cmd+=['--late-slot',str(slot)]
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True)
            try:
                line=proc.stdout.readline(); print(line,end='',flush=True)
                if not line.startswith('READY'): raise RuntimeError('controller failed to start')
                if mode=='recovery':
                    # Send directly here to avoid child startup disturbing the short host test.
                    # Silence is not a process-kill test; the native tutorial uses recovery.py.
                    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
                        for payload,duration in [(b'A1 75',.35),(None,.25),(b'A1 150',.20),(b'A1 25',.35)]:
                            until=time.monotonic()+duration
                            while time.monotonic()<until:
                                if payload: sender.sendto(payload,('127.0.0.1',port))
                                time.sleep(.02)
                output,_=proc.communicate(timeout=15); print(output,end='')
                if proc.returncode != (2 if slot else 0): raise RuntimeError(f'{mode}: unexpected exit {proc.returncode}')
                result=audit(path,cycles,limit,slot,mode=='recovery')
                if mode=='nominal' and result['fallback']!=cycles: raise ValueError('nominal no-advisor run must fall back')
                print(mode,result,flush=True)
            finally:
                if proc.poll() is None: proc.kill(); proc.wait()
        print('HOST INTEGRATION PASS (not QNX)')

if __name__=='__main__': main()
