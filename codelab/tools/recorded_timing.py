"""Read the original R08 timing CSV, independently check its published timing bounds."""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT/'evidence/release_campaign/RVC-01_20261213T002251Z_f781123f'

def main():
    path = E/'runs/R08/timing.csv'
    data = path.read_bytes()
    provenance = json.loads((E/'provenance.json').read_bytes())['files']['runs/R08/timing.csv']
    if len(data) != provenance['bytes'] or hashlib.sha256(data).hexdigest() != provenance['sha256']:
        raise ValueError('published R08 trace hash mismatch')
    with path.open(newline='') as f: rows = list(csv.DictReader(f))
    if len(rows) != 18000: raise ValueError('expected 18,000 rows')
    start = int(rows[0]['deadline_ns'])
    responses = []
    for i,r in enumerate(rows):
        release, wake, finish = (int(r[k]) for k in ('deadline_ns','wake_ns','finish_ns'))
        if not (int(r['slot']) == i+1 and release == start+i*10_000_000 and release <= wake <= finish and int(r['completed']) == int(r['timing_valid']) == 1):
            raise ValueError(f'R08 timing ordering or slot error at row {i+1}')
        responses.append(finish-release)
    maximum = max(responses)
    misses = sum(x >= 10_000_000 for x in responses)
    if (maximum,misses) != (8_999_857,0): raise ValueError('R08 expected bounds differ')
    print(f'RECORDED R08: {len(rows)} cycles; maximum response {maximum/1e6:.6f} ms; margin {(10_000_000-maximum)/1e6:.6f} ms; misses {misses}; hash PASS')

if __name__ == '__main__': main()
