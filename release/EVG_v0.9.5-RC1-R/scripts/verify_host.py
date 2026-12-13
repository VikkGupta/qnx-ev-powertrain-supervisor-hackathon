"""Fresh Linux/Posix GCC verification. Store new logs under build/recheck, not release evidence."""
import pathlib,subprocess,sys,os
r=pathlib.Path(__file__).resolve().parents[1];e=r/'build/recheck';e.mkdir(parents=True,exist_ok=True)
if os.name!='posix':raise SystemExit('This full oracle/mutation runner requires POSIX GCC; use build.py and native component executables on Windows.')
def run(args,log):
 p=subprocess.run(args,cwd=r,capture_output=True,text=True);(e/log).write_text(p.stdout+p.stderr);print(log,p.returncode,flush=True)
 if p.returncode:raise SystemExit(p.returncode)
run([sys.executable,'scripts/build.py'],'build_host.txt')
for n in ['test_energy_v090','test_reference_vectors','test_guardian','test_guardian_time','test_dispatch','test_schedule_math','test_allocation','test_link']:run([str(r/'build/host'/n)],n+'.txt')
for n in ['verify_numeric','verify_allocation_oracle','verify_mutations','verify_allocation_mutations']:run([sys.executable,'scripts/'+n+'.py'],n+'.json')
run([str(r/'build/host/evg_allocation_compare'),str(e/'paired.csv'),str(e/'transition.csv')],'allocation_compare.txt')
run([sys.executable,'scripts/check_allocation_trace.py',str(e/'paired.csv'),str(e/'transition.csv')],'trace_check.json')
for n in ['test_protocol','check_model_parity','test_link_mutations']:run([sys.executable,'integration/'+n+'.py'],n+'.txt')
print('Functional host gates passed. Scheduled runtime timing and QNX target acceptance are separate.')
