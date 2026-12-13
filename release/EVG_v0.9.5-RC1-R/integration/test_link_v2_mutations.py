"""Independent negative controls: deliberately disable v2 safety checks."""
import pathlib,subprocess,tempfile,json,os
r=pathlib.Path(__file__).resolve().parents[1];s=(r/'src/evg_link.c').read_text()
mutants={
 'allow_same_source_new_sequence':('||(l->version==2&&a.source==l->lease.source)',''),
 'unbounded_dynamic_demand':('&&fabs(d-l->demand)<=50+.05*fabs(l->demand)',''),
 'accept_opposite_direction':('d*l->demand>0&&fabs(d-l->demand)<=50+.05*fabs(l->demand)','fabs(fabs(d)-fabs(l->demand))<=50+.05*fabs(l->demand)'),
 'ignore_source_ttl':('&&age(now,l->acquired)&&demand_valid(l,demand)','&&demand_valid(l,demand)'),
 'ignore_version':('p[5]!=version||','((void)version,0)||'),
 'ignore_deadband_exit':('fabs(d)<=5&&fabs(l->demand)<=5&&d*l->demand>=0','fabs(l->demand)<=5&&d*l->demand>=0'),
}
res={}
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d)
 for name,(a,b) in mutants.items():
  assert a in s,name
  f=d/'mutant.c';f.write_text(s.replace(a,b,1));exe=d/'test'
  build=subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-Wall','-Wextra','-Werror','-Icommon',str(f),'tests/test_link_v2.c','-lm','-o',str(exe)],cwd=r,capture_output=True,text=True)
  if build.returncode:res[name]=dict(compiled=False,detected=False,diagnostic=build.stderr);continue
  test=subprocess.run([str(exe)],capture_output=True,text=True);res[name]=dict(compiled=True,detected=test.returncode!=0,failures=[l for l in test.stdout.splitlines() if l.startswith('FAIL')])
print(json.dumps(res,indent=2));raise SystemExit(not all(x['compiled'] and x['detected'] for x in res.values()))
