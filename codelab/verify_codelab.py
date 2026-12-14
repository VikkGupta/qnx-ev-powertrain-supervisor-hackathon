"""Offline learning checks, optional original R08 evidence and POSIX host integration."""
import argparse
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def run(*args):
    subprocess.run([sys.executable,'-B',*map(str,args)], cwd=ROOT,check=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host-integration', action='store_true',help='POSIX host C build and live fault exercises; not QNX')
    a=p.parse_args()
    run('-m','unittest','discover','-s','tests','-v')
    if (ROOT.parent/'evidence/release_campaign/RVC-01_20261213T002251Z_f781123f').is_dir():
        run(ROOT/'tools/recorded_timing.py')
    else:
        print('SKIP recorded R08: install inside EVG-JEV repository',flush=True)
    if a.host_integration: run(ROOT/'tests/host_integration.py')
    print('CODELAB CHECKS PASS; native QNX execution must be verified separately.')

if __name__=='__main__': main()
