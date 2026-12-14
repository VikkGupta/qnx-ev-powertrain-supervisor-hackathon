"""Deterministically orchestrate a real host advisor process kill and restart."""
import argparse
import subprocess
import sys
import time
from pathlib import Path

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('target')
    p.add_argument('--port', type=int, default=49095)
    a = p.parse_args()
    base = [sys.executable, '-B', str(Path(__file__).with_name('advisor.py')), a.target, '--port', str(a.port)]
    child = None
    def start(*args):
        proc = subprocess.Popen(base+list(args))
        print(f'START pid={proc.pid}', flush=True)
        return proc
    def kill(proc):
        proc.kill(); proc.wait(timeout=5)
        print(f'KILLED pid={proc.pid} returncode={proc.returncode}', flush=True)
    try:
        child = start('--share','75'); time.sleep(2)
        if child.poll() is not None: raise RuntimeError('advisor exited prematurely')
        kill(child); child = None; time.sleep(1)
        child = start('--invalid'); time.sleep(1)
        if child.poll() is not None: raise RuntimeError('invalid advisor exited prematurely')
        kill(child); child = None
        child = start('--share','25'); time.sleep(3)
        if child.poll() is not None: raise RuntimeError('restarted advisor exited prematurely')
        print('Sequence complete; check the target trace independently.', flush=True)
    finally:
        if child is not None and child.poll() is None: kill(child)

if __name__ == '__main__':
    main()
