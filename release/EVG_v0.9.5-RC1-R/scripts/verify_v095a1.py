"""Host build and component checks; target HRT acceptance remains separate."""
import pathlib,subprocess,sys,os
r=pathlib.Path(__file__).resolve().parents[1]
for cmd in ([sys.executable,'scripts/verify_v094.py'],[str(r/'build/host'/('test_runtime_timer.exe' if os.name=='nt' else 'test_runtime_timer'))],[sys.executable,'scripts/verify_runtime_mutations_v095a1.py'],[sys.executable,'scripts/verify_native_api_v095a1.py']):subprocess.run(cmd,cwd=r,check=True)
print('A1 component checks complete; actual QNX build and campaign required.')
