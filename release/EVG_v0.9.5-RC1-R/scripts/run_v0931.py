"""Run extended journeys. Full campaign: 7 nominal + paired disturbance cases."""
import argparse,pathlib,subprocess,os,concurrent.futures
r=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);p.add_argument('--jobs',type=int,default=2);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
exe=r/'build/host'/('evg_journey_compare.exe' if os.name=='nt' else 'evg_journey_compare')
cases=[(s,0,'nominal') for s in range(7,14)]+[(s,u,m) for s,u in [(12,3),(13,5)] for m in ['fixed','nominal','oracle']]
def run(x):
 s,u,m=x;n=f'S{s:02}_U{u}_{m}'
 with (out/(n+'.txt')).open('x') as log:subprocess.run([str(exe),str(s),str(u),m,str(out/(n+'_obs.csv')),str(out/(n+'_out.csv'))],stdout=log,stderr=subprocess.STDOUT,check=True)
 print((out/(n+'.txt')).read_text().strip(),flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:list(pool.map(run,cases))
