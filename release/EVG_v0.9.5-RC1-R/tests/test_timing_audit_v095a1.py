"""Independent auditor mutation tests using deliberately corrupted copies of real host trace."""
import copy,pathlib,sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from check_timing_v095a1 import audit,load,compare,PERIOD
if len(sys.argv)!=4:raise SystemExit('usage: test_timing_audit_v095a1.py timing.csv batch.csv baseline.csv')
t,b,base=map(load,sys.argv[1:]);n=len(t);assert n==2400 and audit(t,b,n)['pass'] and compare(base,b)['pass']
mutations=[('early wake','wake_ns',lambda r:str(int(r['deadline_ns'])-1)),('exact deadline completion','finish_ns',lambda r:str(int(r['deadline_ns'])+PERIOD)),('shifted release','deadline_ns',lambda r:str(int(r['deadline_ns'])+1)),('partial steps','steps',lambda r:'9'),('invalid wait','wait_ok',lambda r:'0'),('bad sample','timing_valid',lambda r:'0'),('late dispatch','last_committed_gate_ns',lambda r:str(int(r['deadline_ns'])+PERIOD)),('skipped slot','skipped_after',lambda r:'1'),('invalid jitter','jitter_valid',lambda r:'0')]
for label,field,fn in mutations:
    m=copy.deepcopy(t);m[5][field]=fn(m[5]);assert not audit(m,b,n)['pass'],label;print('PASS detected',label)
assert not audit(t[:-1],b,n)['pass'];print('PASS detected missing trace row')
m=copy.deepcopy(b);m[100]['chemical_j']=str(float(m[100]['chemical_j'])+1);assert not compare(base,m)['pass'];print('PASS detected changed energy')
