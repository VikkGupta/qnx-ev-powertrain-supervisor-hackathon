"""Verify public extract; not a substitute for the private full campaign verifier."""
import csv, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
E=ROOT/'evidence/release_campaign/RVC-01_20261213T002251Z_f781123f'
R=ROOT/'release/EVG_v0.9.5-RC1-R'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def require(ok,msg):
    if not ok: raise ValueError(msg)
for name,v in read(ROOT/'submission_manifest.json').items():
    f=ROOT/name
    require(sha(f)==v['sha256'] and f.stat().st_size==v['bytes'],name+' submission manifest')
for name,h in read(R/'PACKAGE_SHA256.json').items():
    require(sha(R/name)==h, name)
for name,v in read(E/'provenance.json')['files'].items():
    f=E/name
    require(sha(f)==v['sha256'] and f.stat().st_size==v['bytes'],name)
summary=read(E/'campaign_summary.json')
require(len(summary['attempts'])==21,'matrix size')
for a in summary['attempts']:
    p=E/a['trace_dir']; m=a['metrics']
    with (p/'batches.csv').open(newline='') as f: b=list(csv.DictReader(f))
    with (p/'timing.csv').open(newline='') as f: t=list(csv.DictReader(f))
    require(sum(int(x['steps']) for x in b)==m['executed_steps'],a['release_id']+' steps')
    require(sum(int(x['completed']) for x in t)==m['completed_batches'],a['release_id']+' cycles')
    valid=[x for x in t if int(x['completed']) and int(x['timing_valid'])]
    response=max(int(x['finish_ns'])-int(x['deadline_ns']) for x in valid)/1e6
    late=max(int(x['wake_ns'])-int(x['deadline_ns']) for x in t if int(x['wait_ok']))/1e6
    require(abs(response-m['maximum_response_ms'])<1e-8 and abs(late-m['maximum_release_lateness_ms'])<1e-8,a['release_id']+' timing')
    require(int((p/'exit.txt').read_text())==m['exit_code'],a['release_id']+' exit')
    require(abs(float([x for x in b if int(x['steps'])][-1]['chemical_j'])/3600-m['chemical_wh'])<1e-6,a['release_id']+' energy')
    print(a['release_id'], 'raw metric checks PASS; recorded verdict', a['result'])
print('Public trace and source verification PASS (not full custody audit)')
