"""Independent CSV audit. Never import controller/model implementation.
Default tolerances are engineering checks on synthetic double-precision traces.
"""
import argparse,csv,json,math,hashlib,pathlib,re,sys
r=pathlib.Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('runs',type=pathlib.Path);p.add_argument('--report',type=pathlib.Path);p.add_argument('--partial',action='store_true');a=p.parse_args()
conf=json.loads((r/'config/driving_scenarios.json').read_text());h=hashlib.sha256((r/'config/model.json').read_bytes()).hexdigest();assert h=='df0c748355970f6d7e641e910b36e78e1ba2f126a9860e6e779020f216e74449'
fail=[];totals={};traces={};nobs=nbatch=0;worst_balance=worst_power=worst_measure=0.
def ck(cond,where):
 if not cond:fail.append(where)
def close(x,y,tol=1e-7):return math.isfinite(x) and math.isfinite(y) and abs(x-y)<=tol

def truth(u,t):
 if t<8:return .12,.065
 if u==1:return .15,.065
 if u==2:return .12,.13
 if u==3:return .12,.18
 if u==4:
  q=min(1,(t-8)/8);return .12-.03*q,.065+.085*q
 return .12,.065

def profile(s,k,field):
 v=conf['scenarios'][s-1][field];j=k//400;f=(k%400)/400;return v[j]+f*(v[j+1]-v[j])
for path in sorted(a.runs.glob('*_obs.csv')):
 name=path.name[:-8];m=re.fullmatch(r'S(\d\d)_U(\d)_(fixed|nominal|oracle|jev)',name);ck(m is not None,name+' name');
 if not m:continue
 sid,u,mode=int(m[1]),int(m[2]),m[3];obs=list(csv.DictReader(path.open()));out=list(csv.DictReader((a.runs/(name+'_out.csv')).open()));ck(len(obs)==480 and len(out)==2400,name+' row counts');nobs+=len(obs);nbatch+=len(out)
 if len(obs)!=480 or len(out)!=2400:continue
 prior=None;prevshort=0;perf=[]
 for k,row in enumerate(out):
  loc=f'{name} batch {k}';v={key:float(val) for key,val in row.items() if key!='scenario_id'};ck(all(math.isfinite(x) for x in v.values()),loc+' finite');d=profile(sid,k,'demand_nm');ck(row['scenario_id']==f'S{sid:02}' and v['batch']==k and v['model_time_end_ns']==(k+1)*10_000_000 and v['committed_steps']==(k+1)*10,loc+' chronology');ck(close(v['demand_nm'],d),loc+' demand');ck(abs(v['command_front_nm'])<=150+1e-8 and abs(v['command_rear_nm'])<=180+1e-8,loc+' authority caps');ck(v['max_authority_excess_nm']<=1e-8 and abs(v['actual_wheel_nm'])<=abs(d)+1e-8 and v['actual_wheel_nm']*d>=-1e-8,loc+' authority demand');ck(.5<=v['vx_mps']<=80 and .05<=v['soc']<=.95,loc+' domain');ck(v['shortfall_steps']>=prevshort and v['shortfall_steps']<=prevshort+10,loc+' shortfall counter');prevshort=v['shortfall_steps'];
  factor=9*(.97 if d>=0 else 1/.97);ck(close(v['actual_wheel_nm'],factor*(v['actual_front_nm']+v['actual_rear_nm'])),loc+' gear conversion');ck(close(v['command_front_nm'],v['actual_front_nm']) and close(v['command_rear_nm'],v['actual_rear_nm']),loc+' actual torque');
  balance=v['chemical_j']-(v['wheel_j']+v['gear_loss_j']+v['front_loss_j']+v['rear_loss_j']+v['battery_loss_j']+v['aux_j']);worst_balance=max(worst_balance,abs(balance));ck(abs(balance)<1e-5,loc+' energy closure');ck(close(v['chemical_j'],v['discharge_j']-v['recovered_j'],1e-6) and close(v['aux_j'],15*(k+1),1e-6),loc+' energy identity');
  for key in ['discharge_j','recovered_j','front_loss_j','rear_loss_j','battery_loss_j','gear_loss_j','aux_j']:ck(v[key]>=-1e-8 and (prior is None or v[key]>=prior[key]-1e-8),loc+' nonnegative '+key)
  if prior is not None:
   for axle,cap in [('front',150),('rear',180)]:
    z=v['command_'+axle+'_nm'];q=prior['command_'+axle+'_nm'];ck(abs(z)<=abs(q)+20+1e-8 and z*q>=-1e-8,loc+' slew '+axle)
  perf.append((v['actual_wheel_nm'],v['vx_mps'],v['position_m'],v['wheel_j']));prior=v
 for k,row in enumerate(obs):
  loc=f'{name} obs {k}';ck(None not in row and row['scenario_id']==f'S{sid:02}' and int(row['sample_index'])==k and int(row['timestamp_ns'])==k*50_000_000 and float(row['dt_s'])==.05 and int(row['quality_flags'])==0,loc+' schema/time');ck(close(float(row['demand_wheel_torque_nm']),profile(sid,k*5,'demand_nm')) and close(float(row['mu_estimate']),profile(sid,k*5,'mu')) and close(float(row['grade_rad']),profile(sid,k*5,'grade')),loc+' exogenous inputs');
  ck(close(float(row['front_motor_speed_rad_s']),float(row['vehicle_speed_mps'])*9/.338) and close(float(row['rear_motor_speed_rad_s']),float(row['front_motor_speed_rad_s'])),loc+' speed');
  if k==0:
   ck(row['measurement_valid']=='0' and all(not row[key] for key in row if key.startswith('measured_') or key=='measurement_timestamp_ns'),loc+' initial missing measurement');ck(close(float(row['vehicle_speed_mps']),conf['scenarios'][sid-1]['initial_speed_mps']),loc+' initial speed');continue
  ck(row['measurement_valid']=='1' and int(row['measurement_timestamp_ns'])==k*50_000_000-1_000_000,loc+' coherent sample time');q=out[k*5-1];ck(close(float(row['pf']),float(q['command_front_nm'])) and close(float(row['pr']),float(q['command_rear_nm'])) and close(float(row['vehicle_speed_mps']),float(q['vx_mps'])),loc+' prior history');
  af,ar=truth(u,((k*5-1)//100)+(k*5-1)%100/100);powers=[]
  for axle,coef,c,base in [('front',af,.004,350),('rear',ar,.006,600)]:
   t=float(row[f'measured_{axle}_nm']);w=float(row[f'measured_{axle}_rad_s']);pdc=float(row[f'measured_{axle}_dc_w']);err=abs(pdc-(t*w+coef*t*t+c*w*w+base));worst_measure=max(worst_measure,err);ck(err<1e-7,loc+' independent motor power '+axle);ck(close(t,float(q[f'actual_{axle}_nm'])),loc+' coherent torque '+axle);powers.append(pdc)
  term=float(row['measured_battery_terminal_w']);cur=float(row['measured_battery_current_a']);volt=float(row['measured_battery_voltage_v']);err=max(abs(term-sum(powers)-1500),abs(term-cur*volt));worst_power=max(worst_power,err);ck(err<1e-7,loc+' DC bus/battery power');
 totals[name]={'steps':int(prior['committed_steps']),'net_wh':prior['chemical_j']/3600,'wheel_j':prior['wheel_j'],'distance_m':prior['position_m'],'final_speed_mps':prior['vx_mps'],'shortfall_steps':int(prior['shortfall_steps']),'front_loss_wh':prior['front_loss_j']/3600,'rear_loss_wh':prior['rear_loss_j']/3600,'max_authority_excess_nm':prior['max_authority_excess_nm']};traces[name]=perf
comparisons=[]
for name,v in totals.items():
 if not name.endswith('_nominal'):continue
 stem=name[:-8];base=traces[name]
 for mode in ('fixed','oracle','jev'):
  other=stem+'_'+mode
  if other not in totals:continue
  z=totals[other];deltas=[max(abs(x[i]-y[i]) for x,y in zip(base,traces[other])) for i in range(4)];equiv=deltas[0]<=1e-7 and deltas[1]<=1e-8 and deltas[2]<=1e-7 and deltas[3]<=1e-5 and v['shortfall_steps']==z['shortfall_steps'];comparisons.append({'case':stem,'reference':'nominal','mode':mode,'equivalent':equiv,'max_sampled_torque_delta_nm':deltas[0],'max_speed_delta_mps':deltas[1],'max_distance_delta_m':deltas[2],'max_wheel_work_delta_j':deltas[3],'nominal_minus_other_wh':v['net_wh']-z['net_wh'],'relative_improvement_pct':100*(v['net_wh']-z['net_wh'])/abs(v['net_wh']) if equiv and abs(v['net_wh'])>1e-9 else None});ck(equiv,other+' mechanical equivalence')
if not a.partial:
 expected={f'S{s:02}_U0_{m}' for s in range(1,7) for m in ['fixed','nominal','oracle']}|{f'S01_U{u}_{m}' for u in range(1,5) for m in ['fixed','nominal','oracle']}|{'S01_U0_jev','S01_U3_jev'};ck(expected==set(totals),'campaign completeness')
report={'scope':'Offline independent CSV audit; 100 Hz batch outcomes, 20 Hz measurements, not per-step external timing evidence','model_sha256':h,'runs':len(totals),'observations':nobs,'batch_rows':nbatch,'plant_steps':sum(x['steps'] for x in totals.values()),'max_energy_balance_error_j':worst_balance,'max_motor_measurement_error_w':worst_measure,'max_dc_bus_error_w':worst_power,'failures':len(fail),'first_failures':fail[:30],'runs_summary':totals,'comparisons':comparisons}
if a.report:a.report.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k not in ('runs_summary','comparisons')},indent=2));sys.exit(bool(fail))
