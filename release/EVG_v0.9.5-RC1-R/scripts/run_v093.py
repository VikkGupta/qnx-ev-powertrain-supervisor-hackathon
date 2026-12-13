"""Reproduce the 32-run v0.9.3 host campaign without overwriting evidence."""
import argparse,pathlib,os,subprocess,sys
r=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False);exe=r/'build/host'/('evg_dynamic_compare.exe' if os.name=='nt' else 'evg_dynamic_compare')
for s,u in [(s,0) for s in range(1,7)]+[(1,u) for u in range(1,5)]:
 for mode in ('fixed','nominal','oracle'):
  name=f'S{s:02}_U{u}_{mode}'
  with (out/(name+'.txt')).open('x') as log:subprocess.run([str(exe),str(s),str(u),mode,str(out/(name+'_obs.csv')),str(out/(name+'_out.csv'))],stdout=log,stderr=subprocess.STDOUT,check=True)
  print('PASS',name,flush=True)
for u in (0,3):subprocess.run([sys.executable,str(r/'scripts/run_jev_offline.py'),'1',str(u),str(out),'--exe',str(exe)],check=True)
subprocess.run([sys.executable,str(r/'scripts/check_v093.py'),str(out),'--report',str(out/'comparison_report.json')],check=True)
