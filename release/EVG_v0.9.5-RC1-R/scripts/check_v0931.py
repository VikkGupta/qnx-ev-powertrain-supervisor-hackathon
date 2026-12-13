"""Independent extended journey audit: no imports from the implementation.
Checks sampled CSV quantities, not continuous-time dynamics or target timing.
"""
import argparse,csv,json,math,pathlib,bisect,hashlib
r=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('runs',type=pathlib.Path);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args();cfg=json.loads((r/'config/extended_journeys.json').read_text());sc={s['id']:s for s in cfg['scenarios']};dr=cfg['driver'];fail=[];nf=0;summary={};perf={};worst={'energy_balance_j':0.,'measurement_w':0.,'dc_bus_w':0.,'driver_nm':0.,'traction_excess_n':0.};counts={'batch_rows':0,'observations':0,'plant_steps':0}
def ck(ok,where):
 global nf
 if not ok:
  nf+=1
  if len(fail)<30:fail.append(where)
def clip(x,l,h):return max(l,min(h,x))
def close(a,b,t=1e-7):return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=t
def ref(s,k):
 t=k/100;ks=s['knots'];i=min(len(ks)-2,bisect.bisect_right([x[0] for x in ks],t)-1);x,y=ks[i],ks[i+1];f=(t-x[0])/(y[0]-x[0]);return (*(x[j]+f*(y[j]-x[j]) for j in (1,2,3)),(y[1]-x[1])/(y[0]-x[0]))
def truth(u,k,n):
 t=k/n
 if t<.2:return .12,.065
 if u==1:return .15,.065
 if u==2:return .12,.13
 if u==3:return .12,.18
 if u==4:
  z=min(1,(t-.2)/.2)*(1-clip((t-.6)/.2,0,1));return .12-.03*z,.065+.085*z
 if u==5:return .12+.03*clip((t-.4)/.1,0,1),.065+.115*(1-clip((t-.7)/.1,0,1))
 return .12,.065
for f in sorted(a.runs.glob('*_out.csv')):
 name=f.name[:-8];ss,uu,mode=name.split('_');sid=int(ss[1:]);u=int(uu[1:]);s=sc[sid];n=s['duration_s']*100;prev=None;hist=[];obs_expected=[];sq=0;maxerr=0;minv=1e9;maxv=0;max_util=0;min_mu=2.;max_grade=-1.;min_grade=1.
 with f.open() as fd:
  for k,row in enumerate(csv.DictReader(fd)):
   loc=f'{name}:{k}';v={x:float(y) for x,y in row.items() if x!='scenario_id'};ck(all(math.isfinite(x) for x in v.values()),loc+' finite');target,mu,grade,acc=ref(s,k);vx=s['initial_speed_mps'] if prev is None else prev['vx_mps'];err=target-vx;sq+=err*err;maxerr=max(maxerr,abs(err));minv=min(minv,v['vx_mps']);maxv=max(maxv,v['vx_mps']);min_mu=min(min_mu,mu);min_grade=min(min_grade,grade);max_grade=max(max_grade,grade)
   acc_cmd=clip(acc+dr['kp_per_s']*err,-dr['decel_limit_mps2'],dr['accel_limit_mps2']);expected=clip(.338*(2000*acc_cmd+.5*1.225*.5405*vx*abs(vx)+.012*2000*9.81*math.tanh(vx/.5)+2000*9.81*math.sin(grade)),-dr['negative_wheel_nm'],dr['positive_wheel_nm']);d=v['demand_nm'];worst['driver_nm']=max(worst['driver_nm'],abs(d-expected));ck(close(d,expected),loc+' driver');ck(all(close(v[x],y) for x,y in [('target_speed_mps',target),('target_accel_mps2',acc),('mu',mu),('grade_rad',grade)]),loc+' road/reference');ck(row['scenario_id']==ss and v['batch']==k and v['model_time_end_ns']==(k+1)*1e7 and v['committed_steps']==(k+1)*10,loc+' chronology');ck(v['yaw_rate_rad_s']==v['lateral_speed_mps']==0 and .5<=v['vx_mps']<=80 and .05<=v['soc']<=.95,loc+' domain')
   ck(abs(v['command_front_nm'])<=150+1e-8 and abs(v['command_rear_nm'])<=180+1e-8 and v['max_authority_excess_nm']<=1e-8 and abs(v['actual_wheel_nm'])<=abs(d)+1e-8 and d*v['actual_wheel_nm']>=-1e-8,loc+' authority');factor=9*(.97 if d>=0 else 1/.97);ck(close(v['actual_wheel_nm'],factor*(v['actual_front_nm']+v['actual_rear_nm'])),loc+' gear');ck(close(v['command_front_nm'],v['actual_front_nm']) and close(v['command_rear_nm'],v['actual_rear_nm']),loc+' command')
   for axle,frac in [('front',1.48975/2.95),('rear',1.46025/2.95)]:
    force=abs(v['actual_'+axle+'_nm'])*factor/.338;cap=mu*2000*9.81*math.cos(grade)*frac;max_util=max(max_util,force/cap);worst['traction_excess_n']=max(worst['traction_excess_n'],force-cap);ck(force<=cap+1e-7,loc+' traction '+axle)
    q=0 if prev is None else prev['command_'+axle+'_nm'];z=v['command_'+axle+'_nm'];ck(abs(z)<=abs(q)+20+1e-8 and z*q>=-1e-8,loc+' slew '+axle)
   bal=v['chemical_j']-sum(v[x] for x in ['wheel_j','gear_loss_j','front_loss_j','rear_loss_j','battery_loss_j','aux_j']);worst['energy_balance_j']=max(worst['energy_balance_j'],abs(bal));ck(abs(bal)<1e-4 and close(v['chemical_j'],v['discharge_j']-v['recovered_j'],1e-4) and close(v['aux_j'],15*(k+1),1e-6),loc+' energy');ck((0 if prev is None else prev['shortfall_steps'])<=v['shortfall_steps']<=(0 if prev is None else prev['shortfall_steps'])+10,loc+' shortfall');
   for key in ['discharge_j','recovered_j','front_loss_j','rear_loss_j','battery_loss_j','gear_loss_j','aux_j']:ck(v[key]>=-1e-8 and (prev is None or v[key]>=prev[key]-1e-8),loc+' loss monotonic '+key)
   if k%5==0:obs_expected.append((vx,d,mu,grade,prev))
   hist.append((v['actual_wheel_nm'],v['vx_mps'],v['position_m'],v['wheel_j']));prev=v
 ck(len(hist)==n,name+' batch count');counts['batch_rows']+=len(hist);counts['plant_steps']+=int(prev['committed_steps']);perf[name]=hist
 with (a.runs/(name+'_obs.csv')).open() as fd:
  for j,row in enumerate(csv.DictReader(fd)):
   loc=f'{name} obs {j}';vx,d,mu,grade,q=obs_expected[j];ck(row['scenario_id']==ss and int(row['sample_index'])==j and int(row['timestamp_ns'])==j*50000000 and float(row['dt_s'])==.05 and int(row['quality_flags'])==0,loc+' chronology');ck(all(close(float(row[x]),y) for x,y in [('vehicle_speed_mps',vx),('demand_wheel_torque_nm',d),('mu_estimate',mu),('grade_rad',grade),('front_motor_speed_rad_s',vx*9/.338),('rear_motor_speed_rad_s',vx*9/.338)]),loc+' public signals');
   if j==0:ck(row['measurement_valid']=='0' and not row['measurement_timestamp_ns'],loc+' initial missing');continue
   ck(row['measurement_valid']=='1' and int(row['measurement_timestamp_ns'])==j*50000000-1000000,loc+' sample timestamp');af,ar=truth(u,j*5-1,n);ps=[]
   for axle,coef,c,base in [('front',af,.004,350),('rear',ar,.006,600)]:
    t=float(row['measured_'+axle+'_nm']);w=float(row['measured_'+axle+'_rad_s']);dc=float(row['measured_'+axle+'_dc_w']);e=abs(dc-(t*w+coef*t*t+c*w*w+base));worst['measurement_w']=max(worst['measurement_w'],e);ck(e<1e-7 and close(t,q['actual_'+axle+'_nm']) and close(float(row['p'+axle[0]]),q['command_'+axle+'_nm']),loc+' motor '+axle);ps.append(dc)
   term=float(row['measured_battery_terminal_w']);e=max(abs(term-sum(ps)-1500),abs(term-float(row['measured_battery_current_a'])*float(row['measured_battery_voltage_v'])));worst['dc_bus_w']=max(worst['dc_bus_w'],e);ck(e<1e-7,loc+' battery')
 ck(j+1==n//5,name+' obs count');counts['observations']+=j+1
 summary[name]={'duration_s':s['duration_s'],'net_wh':prev['chemical_j']/3600,'distance_m':prev['position_m'],'wheel_j':prev['wheel_j'],'front_loss_wh':prev['front_loss_j']/3600,'rear_loss_wh':prev['rear_loss_j']/3600,'discharge_wh':prev['discharge_j']/3600,'recovered_wh':prev['recovered_j']/3600,'final_speed_mps':prev['vx_mps'],'min_speed_mps':minv,'max_speed_mps':maxv,'tracking_rmse_mps':math.sqrt(sq/n),'max_tracking_error_mps':maxerr,'shortfall_steps':int(prev['shortfall_steps']),'max_axle_grip_utilization':max_util,'min_mu':min_mu,'min_grade_rad':min_grade,'max_grade_rad':max_grade}
 print('AUDITED',name,flush=True)
comparisons=[]
for base in summary:
 if not base.endswith('_nominal'):continue
 for m in ['fixed','oracle','jev']:
  other=base[:-8]+'_'+m
  if other not in summary:continue
  d=[max(abs(x[i]-y[i]) for x,y in zip(perf[base],perf[other])) for i in range(4)];eq=all(x<=t for x,t in zip(d,[1e-7,1e-8,1e-7,1e-4])) and summary[base]['shortfall_steps']==summary[other]['shortfall_steps'];saving=summary[base]['net_wh']-summary[other]['net_wh'];comparisons.append({'case':base[:-8],'mode':m,'equivalent':eq,'max_deltas_torque_speed_distance_work':d,'saving_wh':saving if eq else None,'raw_energy_difference_wh':saving,'saving_pct':100*saving/abs(summary[base]['net_wh']) if eq and summary[base]['net_wh'] else None})
expected={f'S{s:02}_U0_nominal' for s in range(7,14)}|{f'S{s:02}_U{u}_{m}' for s,u in [(12,3),(13,5)] for m in ['fixed','nominal','oracle']};ck(expected<=set(summary),'missing campaign cases')
report={'scope':'Offline sampled CSV checks; yaw disabled; no target timing claims','configuration_sha256':hashlib.sha256((r/'config/extended_journeys.json').read_bytes()).hexdigest(),'runs':len(summary),**counts,'worst':worst,'failures':nf,'first_failures':fail,'summary':summary,'comparisons':comparisons};a.report.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='summary'},indent=2));raise SystemExit(bool(nf))
