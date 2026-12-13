"""Frozen matched closed-loop campaign, no changes to physical runtime."""
import argparse, concurrent.futures, pathlib
from run_v094 import run
from rc1iv_matrix import CASES,CONFIGS
def job(args):
 run(*args);return str(args[3])
def main():
 p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--workers',type=int,default=3);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
 jobs=[(s,u,'adaptive',a.output/f'S{s:02}_U{u}_{fault}_{seed}_{label}',fault,seed,200,e,o) for s,u,fault,seed in CASES for label,(e,o) in CONFIGS.items()]
 jobs.sort(key=lambda j:-(600 if j[0]==13 else 180 if j[0]==12 else 24))
 with concurrent.futures.ProcessPoolExecutor(max_workers=a.workers) as pool:
  for f in concurrent.futures.as_completed([pool.submit(job,j) for j in jobs]):print('DONE',f.result(),flush=True)
if __name__=='__main__':main()
