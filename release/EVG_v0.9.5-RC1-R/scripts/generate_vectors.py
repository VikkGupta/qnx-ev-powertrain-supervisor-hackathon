"""Translate the unchanged Person B JSON inputs/expected results into C assertions.
No expected model values are calculated by production C. The grid test is an
oracle harness, not a production allocator. Status codes only, not reason parity.
"""
import hashlib,json,pathlib,sys
r=pathlib.Path(__file__).resolve().parents[1];p=r/'reference/verification/jev_v09/analytical_reference_vectors_v1.json';raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==(p.with_suffix('.json.sha256').read_text().split()[0]);d=json.loads(raw)
lines=['/* Generated from Person B reference JSON; see scripts/generate_vectors.py. */','#include "evg_motor_loss.h"','#include "evg_battery.h"','#include "evg_energy.h"','#include <stdio.h>','#include <math.h>','static int n,f;','static void chk(const char *s,int ok){++n;if(!ok){++f;printf("FAIL %s\\n",s);}}','static int near(double a,double b){return isfinite(a)&&fabs(a-b)<=1e-8+1e-9*fabs(b);}','int main(void){','evg_motor_power_t m={0},front={0},rear={0};evg_battery_envelope_t e={0};evg_battery_point_t b={0};double tf=0,tr=0,wf=0,wr=0;evg_energy_t en={0};']
def add(s):lines.append(s)
def lit(x):return repr(float(x))
def chk(name,expr):add(f'chk("{name}", {expr});')
def eq(name,expr,v):chk(name,f'near({expr},{lit(v)})')
def loss(p):return '(evg_loss_params_t){'+','.join(lit(p[k]) for k in ('a_w_per_nm2','b_w_per_rad_s','c_w_per_rad_s2','d_w'))+'}'
base=d['battery_parameters'];lims=d['standard_battery_limits'];bp=[v[1] for v in base['ocv_soc_voltage_points']]+[base['resistance_ref_ohm'],-base['resistance_temp_coefficient_per_c']]
def bat(l=lims):return '(evg_battery_params_t){'+','.join(lit(x) for x in bp+[l[k] for k in ('max_discharge_current_a','max_charge_current_a','max_discharge_power_w','max_charge_power_w')])+'}'
def env(i,l=lims):return f'evg_battery_envelope(&{bat(l)},{lit(i["soc"])},{lit(i["temperature_c"])},1,1,&e)==0'
for c in d['motor_loss_cases']:
 i=c['input'];k=c['id'];chk(k,f'evg_motor_loss(&{loss(c["parameters"])},{lit(i["torque_nm"])},{lit(i["angular_speed_rad_s"])},&m)');
 for key,v in c['expected'].items():eq(k+' '+key,'m.'+{'mechanical_power_w':'mechanical','loss_power_w':'loss','dc_power_w':'dc'}[key],v)
for c in d['battery_valid_cases']+d['battery_infeasible_cases']:
 i=c['input'];k=c['id'];chk(k+' envelope',env(i,c.get('limits',lims)));chk(k+' status',f'evg_battery_point(&e,{lit(i["terminal_power_demand_w"])},&b)=='+('0' if 'expected' in c else '2'))
 for key,v in c.get('expected',{}).items():eq(k+' '+key,{'ocv_v':'e.ocv','resistance_ohm':'e.r','discriminant_v2':'b.discriminant','current_a':'b.current','terminal_voltage_v':'b.voltage','terminal_power_w':'b.terminal','chemical_power_w':'b.chemical','resistive_loss_w':'b.loss'}[key],v)
for c in d['combined_axle_cases']:
 i=c['input'];k=c['id'];add(f'wf={lit(i["total_wheel_torque_demand_nm"])}*{lit(i["beta"])};wr={lit(i["total_wheel_torque_demand_nm"])}-wf;');chk(k+' shaft',f'evg_wheel_to_shaft(wf,{lit(i["gear_ratio"])},{lit(i["gear_efficiency"])},&tf)&&evg_wheel_to_shaft(wr,{lit(i["gear_ratio"])},{lit(i["gear_efficiency"])},&tr)');chk(k+' motor',f'evg_motor_loss(&{loss(c["front_motor"])},tf,{lit(i["front_motor_speed_rad_s"])},&front)&&evg_motor_loss(&{loss(c["rear_motor"])},tr,{lit(i["rear_motor_speed_rad_s"])},&rear)');chk(k+' envelope',env(i));chk(k+' battery',f'evg_battery_point(&e,front.dc+rear.dc+{lit(i["auxiliary_power_w"])},&b)==0');
 keys={'front_wheel_torque_nm':'wf','rear_wheel_torque_nm':'wr','front_shaft_torque_nm':'tf','rear_shaft_torque_nm':'tr','front_mechanical_power_w':'front.mechanical','front_loss_power_w':'front.loss','front_dc_power_w':'front.dc','rear_mechanical_power_w':'rear.mechanical','rear_loss_power_w':'rear.loss','rear_dc_power_w':'rear.dc','combined_terminal_power_w':'b.terminal','battery_current_a':'b.current','battery_terminal_voltage_v':'b.voltage','battery_chemical_power_w':'b.chemical','battery_resistive_loss_w':'b.loss'}
 for key,v in c['expected'].items():eq(k+' '+key,keys[key],v)
for c in d['optimizer_analytical_cases']:
 i=c['input'];k=c['id'];n=i['grid_intervals'];add(f'{{unsigned j,best=0;double min=INFINITY;for(j=0;j<={n};j++){{double beta=(double)j/{n};evg_wheel_to_shaft(beta*{lit(i["total_wheel_torque_demand_nm"])},9,.97,&tf);evg_wheel_to_shaft((1-beta)*{lit(i["total_wheel_torque_demand_nm"])},9,.97,&tr);evg_motor_loss(&(evg_loss_params_t){{{lit(c["front_a_w_per_nm2"])},0,0,0}},tf,{lit(i["front_motor_speed_rad_s"])},&front);evg_motor_loss(&(evg_loss_params_t){{{lit(c["rear_a_w_per_nm2"])},0,0,0}},tr,{lit(i["rear_motor_speed_rad_s"])},&rear);if(front.dc+rear.dc<min){{min=front.dc+rear.dc;best=j;}}}}');eq(k,f'(double)best/{n}',c['expected_beta']);add('}')
for c in d['energy_accounting_examples']:
 i=c['input'];k=c['id'];add('en=(evg_energy_t){0};');
 if i['committed']:chk(k+' commit',f'evg_energy_commit(&en,{lit(i["terminal_power_w"])},{lit(i["chemical_power_w"])},{lit(i["resistive_loss_w"])},0,0,{lit(i["terminal_power_w"])},0,{lit(i["duration_s"])})');
 keys={'terminal_net_wh':'en.terminal_j/3600','chemical_net_wh':'en.chemical_j/3600','discharge_chemical_wh':'en.discharge_j/3600','recovered_chemical_wh':'en.recovered_j/3600','resistive_loss_wh':'en.battery_loss_j/3600','elapsed_seconds':f'en.steps*{lit(i["duration_s"])}'}
 for key,v in c['expected'].items():eq(k+' '+key,keys[key],v)
add('printf("Reference assertions: %d/%d passed\\n",n-f,n);return f!=0;}');s='\n'.join(lines)+'\n';out=r/'tests/test_reference_vectors.c'
if '--check' in sys.argv:
 if out.read_text()!=s:raise SystemExit('Reference adapter differs')
else:out.write_text(s)
