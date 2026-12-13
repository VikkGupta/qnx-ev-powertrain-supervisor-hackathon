"""Causal zero-transport-latency offline comparison; no UDP lease claims."""
import argparse,pathlib,subprocess,sys
r=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(r/'integration'))
from shared_model import optimize
p=argparse.ArgumentParser();p.add_argument('scenario',type=int);p.add_argument('uncertainty',type=int);p.add_argument('output',type=pathlib.Path);p.add_argument('--exe',type=pathlib.Path,default=r/'build/host/evg_dynamic_compare');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);name=f'S{a.scenario:02}_U{a.uncertainty}_jev';obs=a.output/(name+'_obs.csv');out=a.output/(name+'_out.csv');log=a.output/(name+'.txt')
if any(x.exists() for x in (obs,out,log)):raise SystemExit('refusing to overwrite')
with log.open('x') as err,subprocess.Popen([str(a.exe.resolve()),str(a.scenario),str(a.uncertainty),'jev',str(obs),str(out)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,bufsize=1) as proc:
 count=0
 try:
  for line in proc.stdout:
   tag,*values=line.split();assert tag=='OBS' and len(values)==5
   o=dict(zip(('demand','wf','wr','soc','temp'),map(float,values)));status,beta,_=optimize(o);proc.stdin.write(f'{status} {beta:.17g}\n');proc.stdin.flush();count+=1
  assert proc.wait()==0 and count==480,(proc.returncode,count)
 finally:
  if proc.poll() is None:proc.kill()
print(name,'PASS',count,'advisory decisions')
