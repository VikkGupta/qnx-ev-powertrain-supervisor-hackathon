"""Sequential, alternating paired full-supervisor replay; no transport or QNX claim."""
import argparse,csv,json,math,pathlib,platform,statistics,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.measurement_faults import SensorBoundary
from shared_model import solve

def pct(v,p):return sorted(v)[math.ceil(len(v)*p)-1]
def summary(v):return dict(n=len(v),mean_ms=statistics.fmean(v),p50_ms=pct(v,.5),p95_ms=pct(v,.95),p99_ms=pct(v,.99),max_ms=max(v),at_least_50ms=sum(t>=50 for t in v))
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('logs',nargs='+',type=pathlib.Path);p.add_argument('--repeats',type=int,default=3);a=p.parse_args();assert a.repeats>=3;a.output.mkdir(parents=True,exist_ok=False)
 raw=[];reports=[];parity=0
 for file in a.logs:
  obs=[json.loads(l) for l in file.open()];ref=None
  def replay(opt,warm=False):
   s=Supervisor(200,'v095-adaptive',opt);sensor=SensorBoundary('M0',94);out=[];times=[]
   for row in obs[:20] if warm else obs:
    t=time.perf_counter_ns();v=sensor.apply(row);result=s.decide(v);times.append((time.perf_counter_ns()-t)/1e6);out.append(result)
   return out,times
  for opt in ('reference','fast'):replay(opt,True)
  for rep in range(a.repeats):
   for opt in (('reference','fast') if rep%2==0 else ('fast','reference')):
    out,ms=replay(opt)
    if ref is None:ref=out
    else:
     for i,(x,y) in enumerate(zip(ref,out)): 
      if x!=y:raise AssertionError((file.name,rep,opt,i))
     parity+=len(out)
    reports.append(dict(log=file.name,repeat=rep,optimizer=opt,**summary(ms)))
    raw.extend(dict(log=file.name,repeat=rep,optimizer=opt,row=i,ms=t) for i,t in enumerate(ms))
  for opt in ('reference','fast'):reports.append(dict(log=file.name,repeat='pooled',optimizer=opt,**summary([r['ms'] for r in raw if r['log']==file.name and r['optimizer']==opt])))
 for name,rows in [('rows.csv',raw),('summary.csv',reports)]:
  with (a.output/name).open('x',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 (a.output/'metadata.json').write_text(json.dumps(dict(platform=platform.platform(),python=sys.version,parity_comparisons=parity,scope='SensorBoundary M0 + Supervisor.decide, excludes UDP serialization and logging; sequential paired replay, host load not controlled by script'),indent=2));print('PASS',parity)
if __name__=='__main__':main()
