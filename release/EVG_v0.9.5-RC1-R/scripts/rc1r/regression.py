"""Re-execute three representative V3 runs and compare archived RC1-IV outcomes."""
import argparse,concurrent.futures,hashlib,json,sys,zipfile
from pathlib import Path
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'scripts'))
from run_v094 import run
CASES=[(1,3),(12,3),(13,5)]
def job(item):
 s,u,out,archive=item;name=f'S{s:02}_U{u}_M0_94_V3';d=out/name;run(s,u,'adaptive',d,'M0',94,200,'v095-adaptive','fast')
 with zipfile.ZipFile(archive) as z:
  same={f:hashlib.sha256((d/f).read_bytes()).digest()==hashlib.sha256(z.read('campaign/'+name+'/'+f)).digest() for f in ('observations.csv','outcomes.csv')}
  # Exclude only the explicitly nondeterministic compute time.
  def normalized(lines):
   for line in lines:
    x=json.loads(line);x.pop('compute_ns',None);yield x
  a=list(normalized((d/'advisor.jsonl').open()));b=list(normalized(z.open('campaign/'+name+'/advisor.jsonl')))
  same['advisor_without_compute_ns']=a==b
 return name,dict(same=same,decisions=len(a),pass_=all(same.values()))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(exist_ok=True,parents=True)
 with concurrent.futures.ProcessPoolExecutor(max_workers=3) as pool:r=dict(pool.map(job,[(s,u,a.output.resolve(),a.archive.resolve()) for s,u in CASES]))
 (a.output/'comparison.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2));sys.exit(not all(x['pass_'] for x in r.values()))
