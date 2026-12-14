"""Reviewer entry point: recorded evidence checks, optional isolated QNX cross-build."""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'release' / 'EVG_v0.9.5-RC1-R'


def run(script, *args):
    subprocess.run([sys.executable, '-B', str(script), *args], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-qnx', action='store_true', help='also cross-build in a disposable copy using installed QNX SDP')
    args = parser.parse_args()
    run(ROOT / 'scripts/verify/verify_submission.py')
    run(ROOT / 'studio/app/build_data.py', '--check')
    run(ROOT / 'scripts/demo/Run_QNX_Recovery_Demo.py', '--repo', str(ROOT), '--timing-proof')
    if args.build_qnx:
        if shutil.which('qcc') is None:
            parser.error('qcc not found; open the configured QNX SDP environment')
        with tempfile.TemporaryDirectory(prefix='evg-review-build-') as tmp:
            copy = Path(tmp) / 'release'
            shutil.copytree(RELEASE, copy)
            if (copy / 'build').exists():
                shutil.rmtree(copy / 'build')
            run(copy / 'scripts/verify_package.py')
            run(copy / 'scripts/build.py', '--qnx', '--runtime-variants')
        run(ROOT / 'scripts/verify/verify_submission.py')
        print('Isolated QNX cross-build PASS; native execution was not performed.')
    print('Reviewer checks PASS; recorded evidence only, not a new native campaign.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
