"""Compare unmodified B model + adapter envelope with C-exported point evidence."""
import csv,math,json
from shared_model import MOTORS,battery_for,ROOT
fail=[];n=0;cases=0
def check(case,name,actual,expected):
    global n;n+=1
    if not math.isclose(actual,float(expected),rel_tol=1e-9,abs_tol=1e-8):fail.append(dict(case=case,field=name,actual=actual,expected=expected))
for r in csv.DictReader((ROOT/'evidence/baseline_v090/c_shared_model_points.csv').open()):
    cases+=1;c=r['case'];w=float(r['omega_radps']);z=float(r['soc']);t=float(r['temp_c']);b,env=battery_for(z,t);powers=[]
    for side,m in zip(('front','rear'),MOTORS):
        x=m.evaluate(float(r[side+'_shaft_nm']),w);powers.append(x.dc_power_w)
        for k,a in [('mechanical_w',x.mechanical_power_w),('loss_w',x.loss_power_w),('dc_w',x.dc_power_w)]:check(c,side+'_'+k,a,r[side+'_'+k])
    for k,a in zip(('ocv_v','resistance_ohm','discharge_limit_w','charge_limit_w'),env):check(c,k,a,r[k])
    power=sum(powers)+float(r['aux_w']);check(c,'demand_w',power,r['demand_w']);v=b.evaluate(power,z,t)
    check(c,'status',0 if v.status.value=='VALID' else 2,r['status'])
    if r['status']=='0':
        for k,a in [('current_a',v.current_a),('terminal_voltage_v',v.terminal_voltage_v),('chemical_w',v.chemical_power_w),('battery_loss_w',v.resistive_loss_w)]:check(c,k,a,r[k])
print(json.dumps(dict(cases=cases,checks=n,failures=fail,scope='C operating-point parity only; adapter alignment, not independent mathematical or physical validation'),indent=2));raise SystemExit(bool(fail))
