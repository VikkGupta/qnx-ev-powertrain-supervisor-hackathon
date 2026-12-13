"""Compile independent negative controls against production link module."""
import pathlib,subprocess,tempfile,json,os
r=pathlib.Path(__file__).resolve().parents[1];s=(r/'src/evg_link.c').read_text();mutants={
 'ignore_parameter_hash':('if(memcmp(h,p+32,32))return 0;','(void)h;'),
 'allow_duplicate_sequence':('a.seq<=l->high_seq','a.seq<l->high_seq'),
 'ignore_source_age_at_dispatch':('&&age(now,l->acquired)&&demand_valid(l,demand)','&&demand_valid(l,demand)'),
 'ignore_demand_change':('&&demand==l->demand','&&(void(demand),1)'),
 'ignore_gate_expiry':('if(lease&&lease->seq&&(!clock_ok||!evg_lease_fresh(lease,now,demand)))','if(lease&&lease->seq&&(!clock_ok||!evg_lease_fresh(lease,now,demand))&&0)'),
 'ignore_session':('a.session!=l->session||',''),
 'ignore_reserved':('if(p[i])return 0;','(void)p[i];'),
}
# C cast syntax for demand mutant.
mutants['ignore_demand_change']=('&&demand_valid(l,demand)','&&((void)demand_valid(l,demand),1)')
res={}
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d)
 for name,(a,b) in mutants.items():
  assert a in s,name
  f=d/'mutant.c';f.write_text(s.replace(a,b,1));exe=d/'test'
  build=subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-Wall','-Wextra','-Werror','-Icommon',str(f),'tests/test_link.c','-lm','-o',str(exe)],cwd=r,capture_output=True,text=True)
  if build.returncode:res[name]=dict(compiled=False,detected=False,diagnostic=build.stderr);continue
  test=subprocess.run([str(exe)],capture_output=True,text=True);res[name]=dict(compiled=True,detected=test.returncode!=0,failures=[l for l in test.stdout.splitlines() if l.startswith('FAIL')])
print(json.dumps(res,indent=2));raise SystemExit(not all(x['compiled'] and x['detected'] for x in res.values()))
