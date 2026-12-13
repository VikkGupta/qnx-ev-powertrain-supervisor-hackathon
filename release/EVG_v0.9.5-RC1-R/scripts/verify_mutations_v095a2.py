"""Small targeted test sensitivity check, isolated temporary copies."""
import pathlib,tempfile,shutil,subprocess,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=[('retention_decay_disabled','integration/adaptive_jev/estimator_v095.py','self.retained_q*=decay','self.retained_q*=1.','test_retention_and_decay'),('invalid_trust_not_cleared','integration/adaptive_jev/estimator_v095.py','if not valid:self.retained_q=0.','if not valid:pass','test_invalid_and_duplicate'),('independent_weights_disabled','integration/adaptive_jev/supervisor.py','weights=[e.q if trusted else 0. for e in self.est]','weights=[min(e.q for e in self.est) if trusted else 0. for e in self.est]','test_per_axle_policy')]
# Invalid-trust mutation needs a test which does not also clear trust via duplicate.
M[1]=(*M[1][:4],'test_invalid_then_low_excitation')
for label,file,old,new,test in M:
 with tempfile.TemporaryDirectory() as td:
  d=pathlib.Path(td)
  for folder in ('integration','config','tests'):shutil.copytree(ROOT/folder,d/folder,ignore=shutil.ignore_patterns('__pycache__'))
  path=d/file;s=path.read_text();assert old in s;path.write_text(s.replace(old,new,1))
  p=subprocess.run([sys.executable,'tests/test_v095a2.py','A2Tests.'+test],cwd=d,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  if p.returncode==0 or 'FAIL:' not in p.stdout:raise SystemExit(f'{label} not caught by assertion: {p.stdout}')
  print('DETECTED',label)
