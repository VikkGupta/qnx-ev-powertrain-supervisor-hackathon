"""Independent physical/evidence audit; no imports from advisor or optimizer."""
import argparse,json,pathlib,math,statistics
from check_v094 import audit_run
EXPECTED={(1,3):2400,(12,3):18000,(13,5):60000,(1,0):2400,(1,1):2400,(12,4):18000}
CASES=[(1,3,'M0',94),(12,3,'M0',94),(13,5,'M0',94),(1,0,'M0',94),(1,3,'M2',731),(1,1,'M0',94),(1,3,'M4',94),(1,3,'M7',94),(12,4,'M0',94)]
def names():
 return [f'S{s:02}_U{u}_{m}' for s,u in EXPECTED for m in ('fixed','nominal','oracle20')]+[f'S{s:02}_U{u}_{f}_{seed}_{e}' for s,u,f,seed in CASES for e in ('E0','E1','E2')]
def main():
 p=argparse.ArgumentParser();p.add_argument('root',type=pathlib.Path);p.add_argument('--report',type=pathlib.Path,required=True);p.add_argument('--allow-partial',action='store_true');a=p.parse_args()
 summaries={};hist={};missing=[];comparisons={};bad=[]
 for n in names():
  d=a.root/n
  if not (d/'run.txt').exists() or not (d/'run.txt').read_text().startswith('PASS '):missing.append(n);continue
  s,u=int(n[1:3]),int(n.split('_')[1][1:]);r,h=audit_run(d);summaries[n]=r;hist[n]=h
  if r['failures'] or r['batches']!=EXPECTED[s,u]:bad.append(n)
  if n.endswith(('_E0','_E1','_E2')):
   records=[json.loads(line) for line in (d/'advisor.jsonl').open()];issues=[]
   if len(records)!=EXPECTED[s,u]//5:issues.append('advisor count')
   for i,x in enumerate(records):
    if x['source']!=i+1 or x['model_ns']!=i*50_000_000 or not math.isfinite(x['beta']) or not 0<=x['beta']<=1:issues.append('chronology or beta')
    if n.endswith('_E2') and 'axle_weights' in x:
     for ax,nom,w,eff in zip(('front','rear'),(.12,.065),x['axle_weights'],x['effective_coefficients']):
      if not 0<=w<=1 or abs(eff-(nom+w*(x[ax]['a']-nom)))>1e-12:issues.append('weight algebra')
      if not x['measurement_valid'] or x['bus_bad']>=20:
       if w!=0:issues.append('untrusted weight')
   r['advisor_audit_issues']=len(issues);r['advisor_first_issues']=issues[:5]
   if issues:bad.append(n)
  print('AUDIT',n,r['failures'],flush=True)
 for n,r in summaries.items():
  base='_'.join(n.split('_')[:2]);b=base+'_nominal';ref=base+'_oracle20';fixed=base+'_fixed'
  if b not in hist or ref not in hist:continue
  delta=[max(abs(x[i]-y[i]) for x,y in zip(hist[b],hist[n])) for i in range(4)] if len(hist[b])==len(hist[n]) else [math.inf]*4
  match=all(x<=t for x,t in zip(delta,(1e-7,1e-8,1e-7,1e-4))) and r['shortfall_steps']==summaries[b]['shortfall_steps']
  if not match:bad.append(n)
  saving=summaries[b]['net_wh']-r['net_wh'];op=summaries[b]['net_wh']-summaries[ref]['net_wh']
  comparisons[n]=dict(mechanical_match=match,max_deltas=delta,saving_wh=saving if match else None,saving_pct=100*saving/summaries[b]['net_wh'] if match else None,recovery_pct=100*saving/op if match and op>1e-6 else None,saving_vs_fixed_wh=summaries[fixed]['net_wh']-r['net_wh'] if match and fixed in summaries else None)
 old=json.loads((pathlib.Path(__file__).resolve().parents[1]/'evidence/v094/audit.json').read_text())['runs']
 parity={}
 for s,u in ((1,3),(12,3),(13,5),(1,0)):
  base=f'S{s:02}_U{u}';n=base+'_M0_94_E0';ref=base+'_adaptive'
  if n in summaries and ref in old:parity[n]=abs(summaries[n]['net_wh']-old[ref]['net_wh'])
 result={'scope':'Offline zero-transport-latency synthetic plant; timing measurements under concurrent host load are not live performance evidence','expected_runs':len(names()),'completed_runs':len(summaries),'missing_runs':missing,'failed_runs':sorted(set(bad)),'baseline_energy_difference_wh':parity,'runs':summaries,'comparisons':comparisons}
 a.report.write_text(json.dumps(result,indent=2,allow_nan=False));print('Audited',len(summaries),'of',len(names()),'failures',len(set(bad)),flush=True)
 return int(bool(bad or any(x>1e-8 for x in parity.values()) or (missing and not a.allow_partial)))
if __name__=='__main__':raise SystemExit(main())
