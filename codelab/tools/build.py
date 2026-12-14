"""Compile the three independent teaching stages outside the frozen release."""
import argparse
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--qnx', action='store_true')
    modes.add_argument('--host', action='store_true', help='POSIX host only, not QNX verification')
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.host and os.name != 'posix':
        p.error('host C build requires a POSIX host; use --qnx on Windows with SDP configured')
    cc = 'qcc' if a.qnx else os.environ.get('CC', 'gcc')
    if shutil.which(cc) is None:
        p.error(f'{cc} not found; configure the toolchain first')
    out = a.out.resolve()
    if out.exists() and any(out.iterdir()):
        p.error('output directory must be empty or absent')
    out.mkdir(parents=True, exist_ok=True)
    for source, name in [('01_hello.c','hello'),('02_periodic.c','periodic'),('03_supervisor.c','supervisor')]:
        command = [cc] + (['-Vgcc_ntox86_64'] if a.qnx else []) + ['-std=c99','-Wall','-Wextra','-Werror','-pedantic','-O2',str(ROOT/'examples'/source)]
        if a.qnx and name == 'supervisor':
            command += ['-lsocket']
        subprocess.run(command+['-o',str(out/name)], check=True)
        print('BUILT', name, flush=True)
    print('QNX cross-build only; run on target' if a.qnx else 'POSIX host build only; not QNX')

if __name__ == '__main__':
    main()
