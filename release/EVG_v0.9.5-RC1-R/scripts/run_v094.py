"""Causal 20 Hz advisory with separate C execution authority."""
import argparse,json,pathlib,subprocess,sys,os,time,math
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from adaptive_jev.observation import from_pipe
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.measurement_faults import SensorBoundary,CONFIG
from shared_model import optimize

def run(s,u,mode,dest,fault='M0',seed=94,grid=200,estimator="v094",optimizer="reference"):
    dest=pathlib.Path(dest);dest.mkdir(parents=True,exist_ok=False)
    (dest/"manifest.json").write_text(json.dumps(dict(scenario=s,uncertainty=u,mode=mode,fault=fault,seed=seed,grid=grid,estimator=estimator,optimizer=optimizer if mode in ("adaptive","jev") else "not_used",integration_version="v0.9.5-RC1-IV"),indent=2))
    exe=ROOT/'build/host'/('evg_dynamic_compare' if s<=6 else 'evg_journey_compare');exe=exe.with_suffix('.exe') if os.name=='nt' else exe
    ctrl='adaptive' if mode in ('adaptive','jev') else mode
    with (dest/'run.txt').open('x') as err,(dest/'advisor.jsonl').open('x') as log:
        cmd=[str(exe),str(s),str(u),ctrl,str(dest/'observations.csv'),str(dest/'outcomes.csv')]
        if ctrl!='adaptive':subprocess.run(cmd,stdout=err,stderr=err,check=True);return
        advisor=Supervisor(grid,estimator,optimizer);sensor=SensorBoundary(fault,seed);count=0
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,bufsize=1) as proc:
            try:
                for line in proc.stdout:
                    o=from_pipe(line);v=sensor.apply(o);t=time.perf_counter_ns()
                    if v is None:status,beta,diag=3,.5,{'state':'missing'}
                    elif mode=='jev':status,beta,obj=optimize(v,grid,optimizer=optimizer);diag={'state':'nominal','nominal_objective_w':obj}
                    else:status,beta,diag=advisor.decide(v)
                    elapsed=time.perf_counter_ns()-t
                    proc.stdin.write(f'{status} {beta:.17g}\n');proc.stdin.flush();count+=1
                    observed=None if v is None else {k:(None if isinstance(x,float) and not math.isfinite(x) else x) for k,x in v.items()}
                    log.write(json.dumps(dict(source=o['source'],model_ns=o['model_ns'],status=status,beta=beta,compute_ns=elapsed,optimizer=optimizer,observed=observed,**diag),allow_nan=False)+'\n')
                if proc.wait()!=0:raise RuntimeError('runner failure')
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
        print(s,u,mode,fault,seed,count,flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('scenario',type=int);p.add_argument('uncertainty',type=int);p.add_argument('mode',choices=['fixed','nominal','oracle','oracle20','jev','adaptive']);p.add_argument('output',type=pathlib.Path);p.add_argument('--fault',choices=CONFIG,default='M0');p.add_argument('--seed',type=int,default=94);p.add_argument('--grid',type=int,default=200);p.add_argument('--estimator',choices=['v094','v095-retain','v095-adaptive'],default='v094');p.add_argument('--optimizer',choices=['reference','fast'],default='reference');a=p.parse_args();run(a.scenario,a.uncertainty,a.mode,a.output,a.fault,a.seed,a.grid,a.estimator,a.optimizer)
if __name__=='__main__':main()
