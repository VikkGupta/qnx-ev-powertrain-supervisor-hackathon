"""Independent selected-candidate arithmetic plus frozen reference parity."""
import argparse,json,math,pathlib,random,sys,dataclasses
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from shared_model import solve,MODEL,V,LIMITS
from adaptive_jev.supervisor import Supervisor

def independent(o,coeff,r):
 c=r.best_candidate
 if c is None:return
 d=o['demand'];w=(o['wf'],o['wr']);f=c.beta;ts=(c.front_motor_torque_nm,c.rear_motor_torque_nm)
 assert 0<=f<=1 and abs(c.front_wheel_torque_nm+c.rear_wheel_torque_nm-d)<1e-8
 assert abs(c.front_wheel_torque_nm-f*d)<1e-8
 dc=0
 for j,(ax,t,omega,L,share) in enumerate(zip(('front','rear'),ts,w,LIMITS,(f,1-f))):
  expected=share*d/V[12+j]*(1/V[14] if d>=0 else V[14]);assert abs(t-expected)<1e-8
  assert -L.max_regen_torque_nm-1e-9<=t<=L.max_motoring_torque_nm+1e-9 and omega<=L.max_angular_speed_rad_s
  if L.max_motoring_mechanical_power_w is not None:assert t*omega<=L.max_motoring_mechanical_power_w+1e-8
  if L.max_regen_mechanical_power_w is not None:assert -t*omega<=L.max_regen_mechanical_power_w+1e-8
  p=MODEL[ax+'_motor'];a=p['a_w_per_nm2'] if coeff is None else coeff[j];dc+=t*omega+a*t*t+p['b_w_per_rad_s']*abs(omega)+p['c_w_per_rad_s2']*omega*omega+p['d_w']
 dc+=V[40];soc=o['soc'];temp=o['temp'];ocv=V[27]+(V[28]-V[27])*2*soc if soc<=.5 else V[28]+(V[29]-V[28])*(2*soc-1);res=V[31]*(1+V[32]*(temp-25))
 current=c.battery_current_a;assert abs(dc-current*(ocv-current*res))<1e-6 and abs(c.battery_chemical_power_w-ocv*current)<1e-6
 assert -V[34]-1e-9<=current<=V[33]+1e-9
 clamp=lambda x:max(0,min(1,x));derate=clamp((V[44]-temp)/(V[44]-V[43]));ds=clamp((soc-V[41])/(MODEL['policy']['discharge_full_soc']-V[41]))*derate;cs=clamp((V[42]-soc)/(V[42]-MODEL['policy']['charge_full_soc']))*derate
 i=min(V[33],ocv/(2*res));pd=min(V[35],i*(ocv-i*res))*ds;pc=min(V[36],V[34]*(ocv+V[34]*res))*cs
 assert -pc-1e-6<=dc<=pd+1e-6

def main():
 p=argparse.ArgumentParser();p.add_argument('report',type=pathlib.Path);p.add_argument('logs',nargs='+',type=pathlib.Path);a=p.parse_args();cases=[]
 for log in a.logs:
  for i,line in enumerate(log.open()):
   o=json.loads(line);cases.append(('recorded',log.name,i,o,None));coeff=o.get('adaptive',{}).get('effective_coefficients')
   if coeff and coeff!=[.12,.065]:cases.append(('recorded',log.name,i,o,coeff))
 rng=random.Random(99501)
 for i in range(1200):
  # Half bounded normal points; half broad and boundary-focused.
  o=dict(demand=rng.uniform(-2400,2400) if i%2 else rng.uniform(-1200,1200),wf=rng.uniform(0,1700) if i%2 else rng.uniform(0,900),wr=rng.uniform(0,1700) if i%2 else rng.uniform(0,900),soc=rng.choice([V[41],V[42],.5,.8,rng.uniform(V[41],V[42])]) if i%2 else rng.uniform(.25,.85),temp=rng.choice([-40,25,55,80,120]) if i%2 else rng.uniform(10,45))
  cases.append(('random','seed99501',i,o,[rng.uniform(.09,.18),rng.uniform(.045,.18)]))
 for i,d in enumerate([0.,1e-12,-1e-12,5.,-5.,150*9*.97,180*9*.97,330*9*.97,-330*9/.97,10000.,-10000.]):
  cases.append(('boundary','explicit',i,dict(demand=d,wf=0.,wr=0.,soc=.8,temp=25.),None))
 totals={};errors=[];max_error=0.;full_mismatch=0
 for cat,name,i,o,coeff in cases:
  stats=totals.setdefault(cat,dict(n=0,feasible=0,infeasible=0));stats['n']+=1
  try:
   x=solve(o,coefficients=coeff);y=solve(o,coefficients=coeff,optimizer='fast');assert x.status==y.status;assert x.feasible_candidate_count==y.feasible_candidate_count
   if x.best_candidate:
    stats['feasible']+=1;assert y.best_candidate and x.best_candidate.beta==y.best_candidate.beta
    delta=abs(x.best_candidate.battery_chemical_power_w-y.best_candidate.battery_chemical_power_w);max_error=max(max_error,delta);assert delta<=max(1e-6,1e-9*abs(x.best_candidate.battery_chemical_power_w));independent(o,coeff,y)
   else:stats['infeasible']+=1;assert y.best_candidate is None
   if x!=y:full_mismatch+=1;raise AssertionError('full result differs')
  except Exception as e:errors.append(dict(category=cat,source=name,row=i,error=repr(e),observation={k:o[k] for k in ('demand','wf','wr','soc','temp')},coefficients=coeff))
 # Invalid values must fail the same way, not silently use reference.
 invalid=[]
 for field,value in [('demand',float('nan')),('wf',-1),('soc',-1),('temp',float('inf'))]:
  o=dict(demand=1.,wf=0.,wr=0.,soc=.8,temp=25.);o[field]=value;classes=[]
  for opt in ('reference','fast'):
   try:solve(o,optimizer=opt);classes.append('NO_ERROR')
   except Exception as e:classes.append(type(e).__name__)
  invalid.append(dict(field=field,exceptions=classes));assert classes[0]==classes[1]!='NO_ERROR'
 report=dict(totals=totals,errors=errors,max_objective_error_w=max_error,full_result_mismatches=full_mismatch,invalid=invalid);a.report.write_text(json.dumps(report,indent=2));print('OPTIMIZER',totals,'errors',len(errors));return int(bool(errors))
if __name__=='__main__':raise SystemExit(main())
