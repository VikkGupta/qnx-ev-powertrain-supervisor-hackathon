"""Independent trace audit for matched RC1-IV campaigns; no optimizer imports."""
import argparse,csv,hashlib,itertools,json,math,pathlib
from check_v094 import audit_run
from rc1iv_matrix import CASES,CONFIGS
# Matrix module contains only frozen inputs.
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pair(a,b):
 errors=[];n=0
 for x,y in itertools.zip_longest(a.open(),b.open()):
  if x is None or y is None:errors.append('length');break
  x,y=json.loads(x),json.loads(y)
  for z in (x,y):
   z.pop('compute_ns');z.pop('optimizer')
  if x!=y:errors.append(n)
  n+=1
 return n,errors[:10],len(errors)
def main():
 p=argparse.ArgumentParser();p.add_argument('campaign',type=pathlib.Path);p.add_argument('report',type=pathlib.Path);a=p.parse_args();runs={};pairs={};bad=[];missing=[]
 for s,u,f,seed in CASES:
  base=f'S{s:02}_U{u}_{f}_{seed}';expected=60000 if s==13 else 18000 if s==12 else 2400
  for label,(est,opt) in CONFIGS.items():
   name=base+'_'+label;d=a.campaign/name
   if not (d/'run.txt').exists() or not (d/'run.txt').read_text().startswith('PASS '):missing.append(name);continue
   rr,_=audit_run(d);runs[name]=rr
   rec=[json.loads(line) for line in (d/'advisor.jsonl').open()]
   if rr['failures'] or rr['batches']!=expected or len(rec)!=expected//5 or any(x['optimizer']!=opt or x['source']!=i+1 or x['model_ns']!=i*50_000_000 for i,x in enumerate(rec)):bad.append(name)
  for left,right in [('V0','V2'),('V1','V3')]:
   x,y=base+'_'+left,base+'_'+right
   if x not in runs or y not in runs:continue
   a1,a2=a.campaign/x,a.campaign/y
   n,errs,k=pair(a1/'advisor.jsonl',a2/'advisor.jsonl')
   same={f:digest(a1/f)==digest(a2/f) for f in ('observations.csv','outcomes.csv')}
   delta=abs(runs[x]['net_wh']-runs[y]['net_wh']);ok=all(same.values()) and not k and delta<=1e-6
   pairs[x+'__'+right]=dict(pass_=ok,decisions=n,decision_mismatches=k,first_mismatches=errs,byte_identical=same,energy_difference_wh=delta)
   if not ok:bad.append(x+'__'+right)
 result=dict(scope='Offline synthetic closed-loop; timing under concurrent load is not operational benchmark',expected_runs=len(CASES)*4,completed_runs=len(runs),missing=missing,failed=bad,runs=runs,pairs=pairs)
 a.report.write_text(json.dumps(result,indent=2,allow_nan=False));print('AUDIT',len(runs),'runs',len(pairs),'pairs',len(bad),'failures',len(missing),'missing');return int(bool(bad or missing))
if __name__=='__main__':raise SystemExit(main())
