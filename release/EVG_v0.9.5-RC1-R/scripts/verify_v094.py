"""Fresh build and functional gates, separate from campaign and target tests."""
import pathlib,subprocess,sys,os
ROOT=pathlib.Path(__file__).resolve().parents[1]
checks=[[sys.executable,'scripts/build.py']]
for n in ('test_energy_v090','test_reference_vectors','test_guardian','test_guardian_time','test_dispatch','test_schedule_math','test_allocation','test_link','test_v093','test_v0931','test_link_v2','test_measurement'):
    checks.append([str(ROOT/'build/host'/(n+('.exe' if os.name=='nt' else '')))])
checks.append([sys.executable,'tests/test_v094.py'])
if os.name=='posix':
    for name in ('integration/test_protocol.py','integration/check_model_parity.py','integration/test_link_mutations.py','integration/test_link_v2_mutations.py','scripts/verify_numeric.py','scripts/verify_allocation_oracle.py'):
        checks.append([sys.executable,name])
for cmd in checks:subprocess.run(cmd,cwd=ROOT,check=True)
print('Functional checks complete. Campaign performance and QNX target gates are separate.')
