"""Independent consumer of offline comparison CSVs. No native solver imported."""
import csv,math,json,sys,pathlib
root=pathlib.Path(__file__).resolve().parents[1]; paths=[pathlib.Path(x) for x in sys.argv[1:]] or [root/'evidence/paired_v091.csv',root/'evidence/transition_v091.csv']
if len(paths)!=2:raise SystemExit('Usage: check_allocation_trace.py paired.csv transition.csv')
config=json.loads((root/'config/model.json').read_text());v={k:x['value'] for k,x in config['plant_parameters'].items()};rw=v['wheel_radius_m'];gF=v['front_gear_ratio'];gR=v['rear_gear_ratio'];eta=v['gear_efficiency']
rows={k:[] for k in ('fixed','optimized','transition')};bad=[]
for path in paths:
    with path.open(newline='') as f:
        for row in csv.DictReader(f):rows[row['mode']].append(row)
summary={};results={}
for mode,rs in rows.items():
    if len(rs)!=4000:bad.append([mode,'row count',len(rs)]);continue
    previous=[0.,0.];batch_prior=[0.,0.];last=[0.,0.];net=work=0.;short=0;fallback=invalid=0;max_authority=0.;records=[]
    for j,r in enumerate(rs):
        def val(key):return float(r[key])
        k,sub=divmod(j,10);d=1200 if mode=='transition' else (1200 if k<100 else 1600 if k<200 else -900 if k<300 else 0)
        def ck(condition,label):
            if not condition:bad.append([mode,k,sub,label])
        ck(int(r['batch'])==k and int(r['substep'])==sub,'order');ck(val('demand_wheel_nm')==d,'demand schedule')
        ck(all(math.isfinite(float(x)) for key,x in r.items() if key!='mode'),'finite')
        f,rr=val('command_front_nm'),val('command_rear_nm');af,ar=val('actual_front_nm'),val('actual_rear_nm');actual=val('actual_wheel_nm')
        if sub==0:
            batch_prior=previous[:];fallback+=bool(int(r['alloc_flags'])&1);invalid+=bool(int(r['alloc_flags'])&8)
        else:ck(abs(f)<=abs(last[0])+1e-8 and abs(rr)<=abs(last[1])+1e-8,'no inter-substep rise')
        ck(abs(val('prior_front_nm')-batch_prior[0])<1e-9 and abs(val('prior_rear_nm')-batch_prior[1])<1e-9,'history')
        for cmd,p,cap in zip([f,rr],batch_prior,[150,180]):
            ck(abs(cmd)<=cap+1e-8 and abs(cmd)<=abs(p)+20+1e-8,'cap/slew');ck(cmd*p>=0,'reversal')
        ck(f*d>=0 and rr*d>=0 and (d!=0 or f==rr==0),'direction');ck(abs(af-f)<1e-8 and abs(ar-rr)<1e-8,'actual command parity')
        wheel=(af*gF+ar*gR)*(eta if d>=0 else 1/eta)
        ck(abs(wheel-actual)<1e-7,'wheel conversion');ck(abs(actual)<=abs(d)+1e-8 and actual*d>=0,'authority')
        ck(abs(val('shortfall_wheel_nm')-(d-actual))<1e-7,'shortfall record');ck(int(r['auth_flags'])==0,'synthetic dispatch')
        max_authority=max(max_authority,max(0,abs(actual)-abs(d)));short+=abs(d-actual)>1e-8
        net+=val('chemical_w')*.001/3600;work+=actual*val('vx_mps')/rw*.001
        ck(abs(val('net_wh')-net)<1e-8 and abs(val('wheel_work_j')-work)<1e-5,'energy integration')
        if mode=='transition' and k>=3:ck(abs(actual-d)<1e-7,'transfer preserves total')
        if mode=='transition' and k in [99,199,299,399]:ck(abs(val('actual_beta')-({99:.75,199:.25,299:.5,399:.5}[k]))<1e-7,'steady transfer/fallback split')
        previous=[f,rr];last=previous[:];records.append((actual,val('vx_mps')))
    summary[mode]=dict(steps=len(rs),shortfall_steps=short,fallback_batches=fallback,bad_pref_batches=invalid,net_wh=net,wheel_work_j=work,max_authority_excess_nm=max_authority);results[mode]=records
if len(results)==3:
    a,b=summary['fixed'],summary['optimized'];delta_t=max(abs(x[0]-y[0]) for x,y in zip(results['fixed'],results['optimized']));delta_v=max(abs(x[1]-y[1]) for x,y in zip(results['fixed'],results['optimized']));dw=abs(a['wheel_work_j']-b['wheel_work_j']);
    if delta_t>1e-7 or delta_v>1e-8 or dw>1e-5 or a['shortfall_steps']!=b['shortfall_steps'] or not b['net_wh']<a['net_wh']:bad.append(['comparison','matched performance/energy'])
    if summary['transition']['fallback_batches']!=200 or summary['transition']['bad_pref_batches']!=100:bad.append(['transition','fallback counts'])
    summary['comparison']=dict(max_torque_delta_nm=delta_t,max_speed_delta_mps=delta_v,wheel_work_difference_j=dw,synthetic_net_energy_reduction_pct=100*(a['net_wh']-b['net_wh'])/a['net_wh'])
print(json.dumps(dict(summary=summary,failures=len(bad),first_failures=bad[:20],scope='Offline CSV reconstruction, not timing or live JEV'),indent=2));raise SystemExit(bool(bad))
