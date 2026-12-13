"""Small negative controls: deliberately break one property at a time.
A mutant is killed only when a named assertion fails, not merely build failure.
"""
import os,pathlib,subprocess,tempfile,json
r=pathlib.Path(__file__).resolve().parents[1];m=[('missing_fixed_loss','evg_motor_loss.c','+p->d;',';','motor mixed terms'),('resistance_sign','evg_battery.c','p->alpha*(t-25)','-p->alpha*(t-25)','battery cold'),('skip_right_segment','evg_power_limit.c','rc=segment(a,b,c,lo,hi,v,1,x);','rc=0; if(v==0) return 0;','quadratic propulsion'),('allow_bad_power','evg_battery.c','if(p>e->discharge||p< -e->charge)return EVG_BAT_INFEASIBLE;','if(0)return EVG_BAT_INFEASIBLE;','battery reject above limit'),('skip_energy_commit','evg_energy.c','*p=trial;return EVG_PLANT_OK;','return EVG_PLANT_OK;','1000 committed steps')]
# Skip-right mutation still references segment in fallback branch. All expected failures explicit.
res=[]
with tempfile.TemporaryDirectory() as td:
 for name,src,old,new,expected in m:
  t=pathlib.Path(td)/src;s=(r/'src'/src).read_text();assert s.count(old)==1,(name,s.count(old));t.write_text(s.replace(old,new));sources=[str(p) for p in (r/'src').glob('*.c') if p.name!=src]+[str(t)];exe=pathlib.Path(td)/'test';subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-O2','-Wall','-Wextra','-Werror','-pedantic','-I'+str(r/'common')]+sources+[str(r/'tests/test_energy_v090.c'),'-lm','-o',str(exe)],check=True);p=subprocess.run([str(exe)],capture_output=True,text=True);ok=p.returncode==1 and ('FAIL '+expected) in p.stdout;res.append({'mutant':name,'killed':ok,'expected_failure':expected,'exit':p.returncode});
print(json.dumps(res,indent=2));raise SystemExit(not all(x['killed'] for x in res))
