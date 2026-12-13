"""Audit bounded batch summaries. Not per-invocation gate-to-use proof."""
import argparse,csv,json,math
p=argparse.ArgumentParser();p.add_argument('trace');p.add_argument('--advisor-log');p.add_argument('--fixed');p.add_argument('--require-live',action='store_true');p.add_argument('--require-drop',action='store_true');p.add_argument('--expected-batches',type=int);p.add_argument('--min-advised-fraction',type=float,default=0);p.add_argument('--require-equivalent',action='store_true');a=p.parse_args()
rows=list(csv.DictReader(open(a.trace)));fail=[];stats=dict(batches=len(rows),steps=0,advised_steps=0,expired_steps=0,fallback_batches=0,unique_advice=0);seqs=set();prior_slot=0;last=0;prev_seq=0;links={};TTL=100_000_000
if a.advisor_log:
 for line in open(a.advisor_log):
  x=json.loads(line);links[x['seq']]=x
for r in rows:
 try:
  slot,seq,source,acq,rec,dec,steps,adv,exp,dispatch=(int(r[k]) for k in ('slot','seq','source','acquired_ns','receipt_ns','decision_ns','steps','advised_steps','expired_steps','last_dispatch_ns'))
  demand,beta,front,rear,vx,pos,chem,wheel,error=(float(r[k]) for k in ('demand_nm','beta','front_nm','rear_nm','vx_mps','pos_m','chemical_j','wheel_j','max_error_nm'))
  def ck(x,msg):
   if not x:fail.append([slot,msg])
  ck(slot>prior_slot,'slot order');prior_slot=slot
  ck(all(map(math.isfinite,(demand,beta,front,rear,vx,pos,chem,wheel,error))),'finite');ck(0<=adv+exp<=steps<=10,'step counts');ck(0<=beta<=1,'beta')
  if steps:
   ck(dispatch>=dec>=last,'monotonic batch times');last=dispatch
   total=(front+rear)*9*(.97 if demand>=0 else 1/.97)
   ck(abs(total)<=abs(demand)+1e-8 and (abs(total)<=1e-8 or total*demand>0),'last command demand authority')
   ck(abs(front)<=150+1e-8 and abs(rear)<=180+1e-8,'last command shaft caps')
  if seq:
   seqs.add(seq);ck(seq>=prev_seq,'sequence order');prev_seq=seq
   ck(source<=slot and 0<acq<=rec<=dec and dec-acq<=TTL and dec-rec<=TTL,'decision freshness')
   if adv and not exp and steps:ck(dispatch-acq<=TTL and dispatch-rec<=TTL,'last dispatch lease age')
   if exp and steps:ck(front==0 and rear==0,'expired last command zero')
   if a.advisor_log:
    x=links.get(seq);ck(x is not None and not x['dropped'] and x['status']==1 and x['source']==source and x['stamp']==acq and x['demand']==demand and x['beta']==beta,'advisor provenance')
  else:
   stats['fallback_batches']+=1;ck(adv==0 and exp==0,'no lease no advised steps')
  stats['steps']+=steps;stats['advised_steps']+=adv;stats['expired_steps']+=exp
 except Exception as e:fail.append(['parse',repr(e)])
stats['unique_advice']=len(seqs)
if not rows:fail.append(['empty'])
if a.expected_batches is not None and (len(rows)!=a.expected_batches or stats['steps']!=10*a.expected_batches):fail.append(['incomplete runtime'])
if a.require_live and (not seqs or not stats['advised_steps']):fail.append(['no live advice executed'])
if a.require_drop and (not seqs or not rows or int(rows[-1]['seq'])!=0):fail.append(['drop did not return to fallback'])
if rows:
 stats['net_wh']=float(rows[-1]['chemical_j'])/3600;stats['wheel_work_j']=float(rows[-1]['wheel_j'])
if a.fixed:
 fixed=list(csv.DictReader(open(a.fixed)))
 if len(fixed)!=len(rows) or not fixed or not rows or any(int(x['steps'])!=10 or int(y['steps'])!=10 or x['slot']!=y['slot'] or x['demand_nm']!=y['demand_nm'] for x,y in zip(fixed,rows)):
  stats['equivalent_performance']=False;stats['comparison_reason']='incomplete or different schedules'
 else:
  dv=max(abs(float(x['vx_mps'])-float(y['vx_mps'])) for x,y in zip(fixed,rows));dp=max(abs(float(x['pos_m'])-float(y['pos_m'])) for x,y in zip(fixed,rows));dw=stats['wheel_work_j']-float(fixed[-1]['wheel_j']);f=float(fixed[-1]['chemical_j'])/3600
  stats.update(max_speed_delta_mps=dv,max_position_delta_m=dp,wheel_work_delta_j=dw,fixed_wh=f,equivalent_performance=dv<=1e-8 and dp<=1e-8 and abs(dw)<=1e-5)
  if stats['equivalent_performance'] and f>0:stats['synthetic_reduction_pct']=100*(f-stats['net_wh'])/f
if a.min_advised_fraction and (not stats['steps'] or stats['advised_steps']/stats['steps']<a.min_advised_fraction):fail.append(['advised coverage below threshold'])
if a.require_equivalent and not stats.get('equivalent_performance'):fail.append(['performance not equivalent'])
if links and any('optimizer_ns' in x for x in links.values()):
 lat=[x['optimizer_ns']/1e6 for x in links.values() if 'optimizer_ns' in x];stats['optimizer_ms_mean']=sum(lat)/len(lat);stats['optimizer_ms_max']=max(lat)
print(json.dumps(dict(summary=stats,failures=fail,scope='Batch-level audit; not per-invocation independent trace or hard RT'),indent=2));raise SystemExit(bool(fail))
