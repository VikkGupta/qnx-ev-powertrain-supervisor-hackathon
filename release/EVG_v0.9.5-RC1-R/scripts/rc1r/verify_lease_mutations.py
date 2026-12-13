"""Compile deliberately broken copies against the real C lease/allocator tests."""
from pathlib import Path
import os,subprocess,tempfile
R=Path(__file__).resolve().parents[2]
s=(R/'src/evg_link.c').read_text()
mutations={
 'omit_horizon':('if(!evg_lease_fresh(&l->lease,end,demand))return EVG_LINK_HORIZON_REJECT;', '/* omitted */'),
 'use_decision_not_horizon':('if(!evg_lease_fresh(&l->lease,end,demand))return EVG_LINK_HORIZON_REJECT;', 'if(!evg_lease_fresh(&l->lease,now,demand))return EVG_LINK_HORIZON_REJECT;'),
 'wrong_horizon_origin':('end=scheduled_release+period;', 'end=now+period;'),
 'off_by_one_horizon':('if(!evg_lease_fresh(&l->lease,end,demand))return EVG_LINK_HORIZON_REJECT;', 'if(!evg_lease_fresh(&l->lease,end-1,demand))return EVG_LINK_HORIZON_REJECT;'),
 'leave_expired_nonzero':('auth->front_nm=0;auth->rear_nm=0;auth->flags|=EVG_AUTH_ADVICE;', 'auth->flags|=EVG_AUTH_ADVICE;'),
}
with tempfile.TemporaryDirectory() as td:
 p=Path(td)
 for name,(old,new) in mutations.items():
  assert s.count(old)==1,name
  f=p/'mutant.c';f.write_text(s.replace(old,new));exe=p/'test'
  subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-O2','-Wall','-Wextra','-Werror','-pedantic','-Icommon',*map(str,sorted(x for x in (R/'src').glob('*.c') if x.name!='evg_link.c')),str(f),'tests/test_link_v2.c','-lm','-o',str(exe)],cwd=R,check=True)
  run=subprocess.run([str(exe)],capture_output=True,text=True,timeout=10)
  assert run.returncode==1 and 'FAIL ' in run.stdout,(name,run.returncode,run.stdout)
  print('DETECTED',name, [x for x in run.stdout.splitlines() if x.startswith('FAIL ')],flush=True)
print(f'{len(mutations)}/{len(mutations)} compiled mutations detected')
