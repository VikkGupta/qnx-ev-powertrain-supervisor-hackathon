"""Compile deliberately broken variants, require a named assertion to fail."""
import pathlib,subprocess,tempfile,os,json
r=pathlib.Path(__file__).resolve().parents[1]
mutants=[
 ('ignore_reversal','evg_allocation.c','if(prior*sign<0)return 0;','if(prior*sign<0)return fabs(prior)+EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM;','reverse first zero'),
 ('ignore_rise','evg_allocation.c','return fabs(prior)+EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM;','return fabs(prior)+1000;','startup slew cap'),
 ('bad_fallback','evg_allocation.c','double beta=.5,q;','double beta=.25,q;','fallback absent'),
 ('ignore_front_tire','evg_allocation.c','a->fc=fmin(tf*a->kf,mu*v[P_M]*v[P_G]*v[P_B]/v[P_L]*v[P_RW]);','a->fc=tf*a->kf;','low friction cap'),
 ('ignore_total_authority','evg_allocation.c','return isfinite(*wheel)&&fabs(*wheel)<=fabs(d)+TOL;','return isfinite(*wheel);','final rejects demand excess'),
 ('ignore_both_total_checks','evg_allocation.c','return isfinite(*wheel)&&fabs(*wheel)<=fabs(d)+TOL;','return isfinite(*wheel);','final rejects demand excess'),
 ('ignore_battery_envelope','evg_battery.c','if(p>e->discharge||p< -e->charge)return EVG_BAT_INFEASIBLE;','if(0)return EVG_BAT_INFEASIBLE;','joint battery propulsion'),
 ('remove_rounding_recovery','evg_allocation.c','if(i==64){double eps=1e-12;','if(0){double eps=1e-12;','edge root regression'),
]
results=[]
with tempfile.TemporaryDirectory() as td:
    for name,file,old,new,expected in mutants:
        t=pathlib.Path(td)/file;source=(r/'src'/file).read_text();assert source.count(old)==1,(name,source.count(old));source=source.replace(old,new)
        if name=='ignore_both_total_checks':source=source.replace('||fabs(delivered)>fabs(demand)+TOL','')
        t.write_text(source);exe=pathlib.Path(td)/'test';sources=[str(p) for p in (r/'src').glob('*.c') if p.name!=file]+[str(t)]
        subprocess.run([os.environ.get('CC','gcc'),'-std=c99','-O2','-Wall','-Wextra','-Werror','-pedantic','-I'+str(r/'common')]+sources+[str(r/'tests/test_allocation.c'),'-lm','-o',str(exe)],check=True)
        p=subprocess.run([str(exe)],capture_output=True,text=True);results.append(dict(mutant=name,expected_failure=expected,exit=p.returncode,killed=p.returncode==1 and ('FAIL '+expected+'\n') in p.stdout))
# The single upstream check is intentionally backed by an independent force
# check. Require that it is masked, and require the combined defect to fail.
for x in results:
    x['expected_masked']=x['mutant']=='ignore_total_authority'
    x['accepted']=(x['exit']==0 and not x['killed']) if x['expected_masked'] else x['killed']
print(json.dumps(results,indent=2));raise SystemExit(not all(x['accepted'] for x in results))
