"""Independent strict-run chronology/coverage screen; no claim about WCET or post-gate call timing."""
import argparse,csv,json,pathlib,math,sys
PERIOD=10_000_000

def audit(timing,batches,expected):
    errors=[]
    def check(ok,msg):
        if not ok: errors.append(msg)
    check(len(timing)==expected,f'timing rows {len(timing)} != {expected}')
    check(len(batches)==expected,f'batch rows {len(batches)} != {expected}')
    late=[];response=[];early=interrupts=0
    start=int(timing[0]['deadline_ns']) if timing else 0
    previous_wake=0
    for i,(r,b) in enumerate(zip(timing,batches),1):
        v={k:int(x) for k,x in r.items()};p=f'slot {i}: '
        d,w,dec,g,c,f=(v[k] for k in ('deadline_ns','wake_ns','decision_ns','last_gate_ns','last_committed_gate_ns','finish_ns'))
        check(v['schema']==1 and v['slot']==i and int(b['slot'])==i,p+'schema/slot')
        check(d==start+(i-1)*PERIOD and d>0,p+'absolute schedule')
        check(d<=w<=dec<=c<=g<=f<d+PERIOD,p+'strict chronology or end-to-end deadline')
        check(w>previous_wake,p+'monotonic wake');previous_wake=w
        check(v['wait_ok']==1 and v['wait_error']==0 and v['timing_valid']==1 and v['completed']==1 and v['steps']==10 and v['skipped_after']==0,p+'incomplete or invalid timing')
        check(v['jitter_valid']==int(i>1),p+'jitter availability')
        check(v['cpu_ns']>=0 and v['elapsed_ns']>0,p+'timing samples')
        check(int(b['steps'])==10 and int(b['decision_ns'])==dec and int(b['last_dispatch_ns'])==c,p+'batch trace mismatch')
        check(int(b['acquired_ns'])==v['acquired_ns'] and int(b['receipt_ns'])==v['receipt_ns'],p+'lease trace mismatch')
        if int(b['advised_steps'])==10:
            check(0<v['acquired_ns']<=v['receipt_ns']<=dec and c-v['acquired_ns']<=100_000_000 and c-v['receipt_ns']<=100_000_000,p+'full advised batch lease age')
        check(0<=int(b['advised_steps'])<=10 and 0<=int(b['expired_steps'])<=10,p+'step counters')
        check(all(math.isfinite(float(b[k])) for k in ('demand_nm','front_nm','rear_nm','vx_mps','pos_m','chemical_j','wheel_j','max_error_nm')),p+'nonfinite output')
        late.append(w-d);response.append(f-d);early+=v['early_wakes'];interrupts+=v['interrupts']
    def stats(x):
        if not x:return None
        x=sorted(x)
        return {'mean_us':sum(x)/len(x)/1000,'p99_us':x[math.ceil(.99*len(x))-1]/1000,'p999_us':x[math.ceil(.999*len(x))-1]/1000,'max_us':x[-1]/1000}
    return {'pass':not errors,'expected':expected,'timing_rows':len(timing),'batch_rows':len(batches),'release_lateness':stats(late),'completion_response':stats(response),'early_wake_retries':early,'interrupts':interrupts,'failures':len(errors),'first_errors':errors[:20], 'scope':'strict successful-run CSV screen, not proof of actual actuation or worst-case bounds; partial/failed runs must be retained separately'}

def load(p):
    with open(p,newline='') as f:return list(csv.DictReader(f))

def compare(base,candidate):
    # Absolute timestamps are intentionally excluded. Compare non-live physical trajectory,
    # torque, energy and fallback counts exactly as serialized, not just endpoint values.
    fields=('slot','seq','source','steps','advised_steps','expired_steps','demand_nm','beta','front_nm','rear_nm','vx_mps','pos_m','chemical_j','wheel_j','max_error_nm')
    if len(base)!=len(candidate):return {'pass':False,'reason':'row count differs'}
    if not base or any(int(r['seq']) for r in base+candidate):return {'pass':False,'reason':'empty or live comparator not supported'}
    mismatch=[(i,k) for i,(a,b) in enumerate(zip(base,candidate),1) for k in fields if a[k]!=b[k]]
    return {'pass':not mismatch,'rows':len(base),'fields':len(fields),'mismatches':len(mismatch),'first_mismatches':mismatch[:20]}

def main():
    p=argparse.ArgumentParser();p.add_argument('timing');p.add_argument('batches');p.add_argument('--expected',type=int,required=True);p.add_argument('--baseline-batches');p.add_argument('--report',type=pathlib.Path);a=p.parse_args()
    if a.expected<=0:p.error('expected must be positive')
    t,b=load(a.timing),load(a.batches);res=audit(t,b,a.expected)
    if a.baseline_batches:
        res['physical_comparison']=compare(load(a.baseline_batches),b);res['pass'] &= res['physical_comparison']['pass']
    text=json.dumps(res,indent=2);print(text)
    if a.report:
        with a.report.open('x') as f:f.write(text+'\n')
    return 0 if res['pass'] else 1
if __name__=='__main__':sys.exit(main())
