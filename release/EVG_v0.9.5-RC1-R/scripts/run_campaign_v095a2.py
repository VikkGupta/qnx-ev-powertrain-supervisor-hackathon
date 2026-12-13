"""A2 closed-loop campaign, frozen configs and independent output directories."""
import argparse, pathlib, concurrent.futures
from run_v094 import run
CANDIDATES={'E0':'v094','E1':'v095-retain','E2':'v095-adaptive'}
# Holdout is designated before running, not used for candidate tuning.
CASES=[(1,3,'M0',94),(12,3,'M0',94),(13,5,'M0',94),(1,0,'M0',94),(1,3,'M2',731),(1,1,'M0',94),(1,3,'M4',94),(1,3,'M7',94),(12,4,'M0',94)]
def job(args):run(*args);return str(args[3])
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--workers',type=int,default=3);p.add_argument('--grid',type=int,default=200);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
 jobs=[]
 for s,u in [(1,3),(12,3),(13,5),(1,0),(1,1),(12,4)]:
  for mode in ('fixed','nominal','oracle20'):
   jobs.append((s,u,mode,a.output/f'S{s:02}_U{u}_{mode}','M0',94,a.grid,'v094'))
 for s,u,fault,seed in CASES:
  for c,e in CANDIDATES.items():jobs.append((s,u,'adaptive',a.output/f'S{s:02}_U{u}_{fault}_{seed}_{c}',fault,seed,a.grid,e))
 # Largest cases first to reduce idle time at end.
 jobs.sort(key=lambda j:-(600 if j[0]==13 else 180 if j[0]==12 else 24))
 with concurrent.futures.ProcessPoolExecutor(max_workers=a.workers) as pool:
  for future in concurrent.futures.as_completed([pool.submit(job,j) for j in jobs]):print('DONE',future.result(),flush=True)
if __name__=='__main__':main()
