"""Independent evidence checker. Imports no JEV/EVG implementation.
Expected plant equations, torque sign and cadence are evaluated from the public
model contract; known truth is used only here, never in the advisor process.
"""
import argparse,csv,json,math,pathlib,statistics,collections

def truth(s,u,k,n):
    clip=lambda x:max(0,min(1,x))
    if u==0:return .12,.065
    if s<=6:
        if k<800:return .12,.065
        if u==1:return .15,.065
        if u==2:return .12,.13
        if u==3:return .12,.18
        f=clip((k-800)/800);return .12-.03*f,.065+.085*f
    t=k/n
    if t<.2:return .12,.065
    if u==1:return .15,.065
    if u==2:return .12,.13
    if u==3:return .12,.18
    if u==4:
        f=clip((t-.2)/.2)*(1-clip((t-.6)/.2));return .12-.03*f,.065+.085*f
    return .12+.03*clip((t-.4)/.1),.065+.115*(1-clip((t-.7)/.1))

def forecasts(records):
    by_time={r['model_ns']:r['observed']['demand'] for r in records if r.get('observed') is not None};res={}
    for h in (50,100,250,500,1000):
        for kind in ('persistence','trend'):
            errors=[];coverage=[];widths=[];past=collections.deque(maxlen=200);pending=collections.deque()
            for r in records:
                if 'forecast' not in r:continue
                t=r['model_ns']+h*1000000
                if t not in by_time:continue
                err=r['forecast'][str(h)][kind]-by_time[t]
                # At forecast issuance, use only errors whose target has matured.
                while pending and pending[0][0]<=r['model_ns']:
                    past.append(pending.popleft()[1])
                if len(past)>=20:
                    radius=sorted(past)[math.ceil(.9*len(past))-1];coverage.append(abs(err)<=radius);widths.append(radius)
                pending.append((t,abs(err)));errors.append(err)
            if errors:res[f'{h}ms_{kind}']={'n':len(errors),'mae_nm':statistics.mean(map(abs,errors)),'rmse_nm':math.sqrt(statistics.mean(e*e for e in errors)),'bias_nm':statistics.mean(errors),'causal_empirical_90pct_interval_coverage':statistics.mean(coverage) if coverage else None,'mean_halfwidth_nm':statistics.mean(widths) if widths else None,'interval_scope':'postprocessed chronological forecasts; not live confidence'}
    return res

def audit_run(d):
    s,u=map(int,(d.name.split('_')[0][1:],d.name.split('_')[1][1:]));bad=[];hist=[];balance=0.;authority=0.;prev=None
    def check(ok,msg):
        if not ok:bad.append(msg)
    with (d/'outcomes.csv').open() as fp:
        for k,r in enumerate(csv.DictReader(fp)):
            v={x:float(y) for x,y in r.items() if x!='scenario_id'};check(all(math.isfinite(x) for x in v.values()),f'{k}:finite')
            dem,act=v['demand_nm'],v['actual_wheel_nm'];authority=max(authority,max(0,abs(act)-abs(dem)));check(abs(act)<=abs(dem)+1e-8 and act*dem>=-1e-8 and v['max_authority_excess_nm']<=1e-8,f'{k}:authority')
            check(v['batch']==k and v['model_time_end_ns']==(k+1)*1e7 and v['committed_steps']==10*(k+1),f'{k}:chronology')
            bal=abs(v['chemical_j']-sum(v[x] for x in ('wheel_j','gear_loss_j','front_loss_j','rear_loss_j','battery_loss_j','aux_j')));balance=max(balance,bal);check(bal<1e-4,f'{k}:energy_balance')
            check(abs(v['command_front_nm'])<=150+1e-8 and abs(v['command_rear_nm'])<=180+1e-8,f'{k}:torque_limit')
            factor=9*(.97 if dem>=0 else 1/.97);check(abs(act-factor*(v['actual_front_nm']+v['actual_rear_nm']))<1e-7,f'{k}:gear')
            hist.append((act,v['vx_mps'],v['position_m'],v['wheel_j']));prev=v
    n=len(hist);mismatch=0.;count=0
    with (d/'observations.csv').open() as fp:
        for j,r in enumerate(csv.DictReader(fp)):
            count+=1;check(int(r['sample_index'])==j and int(r['timestamp_ns'])==j*50000000,f'{j}:sample_time')
            if j==0:check(r['measurement_valid']=='0',f'{j}:initial_missing');continue
            check(r['measurement_valid']=='1' and int(r['measurement_timestamp_ns'])==j*50000000-1000000,f'{j}:measurement_time')
            a=truth(s,u,j*5-1,n)
            for ax,coef,c,base in zip(('front','rear'),a,(.004,.006),(350,600)):
                t=float(r[f'measured_{ax}_nm']);w=float(r[f'measured_{ax}_rad_s']);p=float(r[f'measured_{ax}_dc_w']);delta=abs(p-(t*w+coef*t*t+c*w*w+base));mismatch=max(mismatch,delta);check(delta<1e-7,f'{j}:measurement_model_{ax}')
    check(count==n//5,'observation_count');summary={'batches':n,'observations':count,'net_wh':prev['chemical_j']/3600,'wheel_j':prev['wheel_j'],'distance_m':prev['position_m'],'final_speed_mps':prev['vx_mps'],'shortfall_steps':int(prev['shortfall_steps']),'max_authority_excess_nm':authority,'max_energy_balance_error_j':balance,'max_measurement_error_w':mismatch,'failures':len(bad),'first_failures':bad[:10]}
    log=d/'advisor.jsonl'
    if log.exists() and log.stat().st_size:
        records=[json.loads(line) for line in log.open()];q=[r.get('q',0) for r in records];times=sorted(r['compute_ns']/1e6 for r in records);summary.update(advice_records=len(records),adaptive_fraction=sum(x>0 for x in q)/len(q),mean_q=statistics.mean(q),mean_compute_ms=statistics.mean(times),p95_compute_ms=times[math.ceil(.95*len(times))-1],max_compute_ms=max(times),forecast=forecasts(records))
        errs={'front':[],'rear':[]};after={'front':[],'rear':[]}
        for r in records:
            if 'front' not in r:continue
            k=max(0,(r['model_ns']-1000000)//10000000);a=truth(s,u,k,n)
            for ax,expected,bounds in zip(('front','rear'),a,((.09,.18),(.045,.18))):
                est=r[ax]['a'];check(bounds[0]-1e-12<=est<=bounds[1]+1e-12,'estimate_bounds');err=est-expected;errs[ax].append(err)
                if r['q']>=.8:after[ax].append(err)
            if r.get('observed') is not None:check(not any(x in r['observed'] for x in ('actual_a','truth','uncertainty_id','future_demand')),'private_fields')
        if errs['front']:summary['parameter_rmse']={a:math.sqrt(statistics.mean(e*e for e in x)) for a,x in errs.items()};summary['high_confidence_parameter_rmse']={a:math.sqrt(statistics.mean(e*e for e in x)) if x else None for a,x in after.items()}
        summary['failures']=len(bad);summary['first_failures']=bad[:10]
    return summary,hist

def audit_live(d):
    a=[json.loads(x) for x in (d/'advisor.jsonl').open()];by_source={x['source']:x for x in a if 'source' in x};status=json.loads((d/'status.json').read_text());bad=[];used=0;total=0;expired=0;fallback=0;used_sequences=[];used_decisions=[];fallback_decisions=[];limit=100000000
    for r in csv.DictReader((d/'batches.csv').open()):
        total+=1;steps=int(r['advised_steps']);expired+=int(r['expired_steps']);src=int(r['source']);dem=float(r['demand_nm']);beta=float(r['beta'])
        f=float(r['front_nm']);rear=float(r['rear_nm']);wheel=(f+rear)*9*(.97 if dem>=0 else 1/.97)
        if abs(f)>150+1e-8 or abs(rear)>180+1e-8 or abs(wheel)>abs(dem)+1e-8 or wheel*dem< -1e-8:bad.append('sampled live torque authority')
        if not src:fallback+=1;fallback_decisions.append(int(r['decision_ns']));continue
        used+=1;used_sequences.append(int(r['seq']));used_decisions.append(int(r['decision_ns']));o=by_source.get(src)
        if not o:bad.append('unknown source');continue
        if o['dropped'] or o['status']!=1 or int(r['seq'])!=o['seq'] or abs(beta-o['beta'])>1e-12:bad.append('wrong advisory')
        acquired=int(r['acquired_ns']);receipt=int(r['receipt_ns']);decision=int(r['decision_ns']);last=int(r['last_dispatch_ns']);sd=o['demand'];same=(abs(dem)<=5 and abs(sd)<=5 and dem*sd>=0) if abs(dem)<=5 or abs(sd)<=5 else dem*sd>0 and abs(dem-sd)<=50+.05*abs(sd)+1e-10
        if acquired!=o['stamp'] or not acquired<=receipt<=decision<=acquired+limit or not same:bad.append('lease admission')
        if steps==int(r['steps']) and (last-acquired>limit or last-receipt>limit):bad.append('expired advised final step')
    drops=[x for x in a if x['dropped']];replies=[x for x in a if not x['dropped']]
    restart={}
    if status.get('restart_events'):
        killed,ready=(x['monotonic_ns'] for x in status['restart_events']);after=[t for t in used_decisions if t>=ready];during=[t for t in fallback_decisions if killed+limit<=t<ready];restart=dict(fallback_batches_during_restart=len(during),accepted_after_restart=bool(after),restart_recovery_ms=(min(after)-ready)/1e6 if after else None)
        if not during or not after:bad.append('restart fallback/recovery not demonstrated')
    return dict(**status,**restart,batches=total,valid_advised_batches=used,advice_coverage=used/total,fallback_batches=fallback,expired_steps=expired,dropped_replies=len(drops),accepted_after_drop=bool(drops and any(seq>drops[-1]['seq'] for seq in used_sequences)),faults=len(bad),first_failures=bad[:10],max_advisor_ms=max(x['optimizer_ns'] for x in a)/1e6)

def main():
    p=argparse.ArgumentParser();p.add_argument('roots',nargs='+',type=pathlib.Path);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args();summ={};hist={};live={}
    for root in a.roots:
        for d in sorted(root.iterdir()):
            if not d.is_dir():continue
            if (d/'outcomes.csv').exists():
                summ[d.name],hist[d.name]=audit_run(d);print('AUDIT',d.name,summ[d.name]['failures'],flush=True)
            elif (d/'batches.csv').exists() and (d/'status.json').exists():live[d.name]=audit_live(d)
    comp={}
    for name in summ:
        if name.endswith('_nominal'):continue
        case='_'.join(name.split('_')[:2]);base=case+'_nominal';ref=case+'_oracle20'
        if base not in summ:continue
        b,z=hist[base],hist[name];deltas=[max(abs(x[i]-y[i]) for x,y in zip(b,z)) for i in range(4)] if len(b)==len(z) else [math.inf]*4
        matched=all(x<=t for x,t in zip(deltas,(1e-7,1e-8,1e-7,1e-4))) and summ[base]['shortfall_steps']==summ[name]['shortfall_steps'];saving=summ[base]['net_wh']-summ[name]['net_wh'];opportunity=summ[base]['net_wh']-summ[ref]['net_wh'] if ref in summ else 0
        comp[name]=dict(matched=matched,max_deltas_torque_speed_distance_work=deltas,raw_saving_wh=saving,saving_wh=saving if matched else None,energy_penalty_pct=-100*saving/abs(summ[base]['net_wh']),recovery=saving/opportunity if matched and opportunity>1e-6 else None)
    result=dict(scope='Independent sampled offline and host UDP evidence; no QNX or physical vehicle validation',runs=summ,comparisons=comp,live=live)
    a.report.write_text(json.dumps(result,indent=2,allow_nan=False));print('Audited',len(summ),'offline runs and',len(live),'live runs');raise SystemExit(any(x['failures'] for x in summ.values()) or any(x['faults'] for x in live.values()))
if __name__=='__main__':main()
