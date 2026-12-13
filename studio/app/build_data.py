"""Build deterministic, offline presentation data from the published RVC-01 extract.
Run from anywhere: python studio/app/build_data.py [--check]
No source, evidence, replay, or existing submission manifest is modified.
"""
import argparse, csv, hashlib, json, math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
APP = Path(__file__).resolve().parent
CAMPAIGN = 'RVC-01_20261213T002251Z_f781123f'
E = ROOT / 'evidence' / 'release_campaign' / CAMPAIGN
LABELS = {'R01':'Standalone baseline','R02':'Adaptive allocation','R03':'Advisor restart','R05':'Lease / horizon rejection','R06':'Constraint enforcement','R07':'Injected deadline stop','R08':'180 s integrated journey','R09':'Measurement fault (M2)','R10':'Advisor dropout'}
FAULTS = ('Wrong session','Invalid beta','Replay','Stale advice','Unknown source','Wrong version','Bad hash','Oversize','NaN beta','Infinite beta','Bad status','Truncated')
LABELS.update({f'R04.{i:02}':s for i,s in enumerate(FAULTS,1)})
FIELDS = ['slot','t','speed','distance','demand','front','rear','beta','share','chem','wheel','steps','advised','expired','error','horizon','late','response','margin','cpu','elapsed','source','seq','completed']
ADVISOR_FIELDS = ['t','source','seq','soc','temp','proposal','nominal','rearA','frontA','rearQ','rearTrusted','optimizerMs','dropped','state']
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(p.read_bytes())
def sha(b): return hashlib.sha256(b).hexdigest()
def csvrows(p):
    with p.open(newline='',encoding='utf-8') as f: return list(csv.DictReader(f))
def close(a,b,tol=1e-7): return abs(a-b)<=tol

def number(v):
    return v if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) else None

def build():
    prov=read(E/'provenance.json')
    for rel,identity in prov['files'].items():
        blob=(E/rel).read_bytes(); require(len(blob)==identity['bytes'] and sha(blob)==identity['sha256'], f'Provenance mismatch: {rel}')
    campaign=read(E/'campaign_summary.json'); energy=read(E/'energy_comparison.json'); runs={}; metrics=[]
    require(campaign['campaign_id']==CAMPAIGN and len(campaign['attempts'])==21 and campaign['status']=='PASS','Unexpected campaign')
    for a in campaign['attempts']:
        id=a['release_id']; p=E/a['trace_dir']; m=a['metrics']; raw=csvrows(p/'batches.csv'); timings=csvrows(p/'timing.csv'); audit=read(p/'audit.json')['metrics']
        batches={int(r['slot']):r for r in raw if int(r['steps'])>0}; require(len(batches)==len(raw),id+' duplicate/empty batch')
        require(len(timings)==len({r['slot'] for r in timings}),id+' duplicate timing slot')
        samples=[]; committed=0
        for i,r in enumerate(timings,1):
            slot=int(r['slot']); done=int(r['completed'])==1; b=batches.get(slot)
            require(slot==i and done==(b is not None),id+' slot alignment')
            release=int(r['deadline_ns']); late=(int(r['wake_ns'])-release)/1e6 if int(r['wait_ok']) else None
            response=(int(r['finish_ns'])-release)/1e6 if done and int(r['timing_valid']) else None
            margin=10-response if response is not None else None
            if done:
                steps=int(b['steps']); committed+=steps
                f,g=float(b['front_nm']),float(b['rear_nm']); share=f/(f+g) if abs(f+g)>1e-12 else None
                vals=[committed/1000,float(b['vx_mps'])*3.6,float(b['pos_m']),float(b['demand_nm']),f,g,float(b['beta']),share,float(b['chemical_j'])/3600,float(b['wheel_j'])/3600,steps,int(b['advised_steps']),int(b['expired_steps']),float(b['max_error_nm']),int(b['horizon_reject'])]
                require(0<=vals[11]<=steps,id+' advised steps')
            else: vals=[None]*15
            samples.append([slot,*vals,late,response,margin,int(r['cpu_ns'])/1e6 if done else None,int(r['elapsed_ns'])/1e6 if done else None,int(b['source']) if done else None,int(b['seq']) if done else None,done])
        require(committed==m['executed_steps'] and sum(r[-1] for r in samples)==m['completed_batches'],id+' cycle count')
        require(sum(r[12] or 0 for r in samples)==m['advised_steps'],id+' advisory count')
        require(close(max(r[16] for r in samples if r[16] is not None),m['maximum_release_lateness_ms']) and close(max(r[17] for r in samples if r[17] is not None),m['maximum_response_ms']),id+' timing metrics')
        require(close(samples[m['completed_batches']-1][9],m['chemical_wh']),id+' energy')
        # Cross-check the four existing official exports against the original raw CSV fields.
        replay=ROOT/'studio'/'replay'/f'{id}-1.json'
        if replay.exists():
            d=read(replay); require(len(d['samples'])==m['completed_batches'] and len(d['releases'])==len(samples),id+' replay lengths')
            for s,x in zip(d['samples'],samples):
                require(int(s['slot'])==x[0] and close(s['t_model_s'],x[1]) and close(s['vx_mps']*3.6,x[2]) and close(s['chemical_j']/3600,x[9]) and s['advised_steps']==x[12],id+' replay sample mismatch')
            for s,x in zip(d['releases'],samples):
                require(int(s['slot'])==x[0] and s['completed']==x[-1] and close(s['release_late_ns']/1e6,x[16]),id+' replay timing mismatch')
        adv=[]
        for path in sorted(p.glob('advisor*.jsonl')):
            for line in path.read_text(encoding='utf-8').splitlines():
                r=json.loads(line); t=number(r.get('model_ns'))
                if t is None: continue
                ad=r.get('adaptive') or {}; rear=ad.get('rear') or {}; front=ad.get('front') or {}
                adv.append([t/1e9,number(r.get('source')),number(r.get('seq')),number(r.get('soc')),number(r.get('temp')),number(r.get('beta')),number(ad.get('nominal_beta')),number(rear.get('a')),number(front.get('a')),number(rear.get('q')),rear.get('measurement_trusted') if isinstance(rear.get('measurement_trusted'),bool) else None,number(r.get('optimizer_ns'))/1e6 if number(r.get('optimizer_ns')) is not None else None,r.get('dropped') if isinstance(r.get('dropped'),bool) else None,ad.get('state')])
        adv.sort(key=lambda r:r[0]);
        # Full-resolution native slot stream, separate advisor observation clock. No forward fill of missing plant slots.
        entry={'id':id,'label':LABELS[id],'verdict':a['result'],'runtime':a['runtime'],'independent':a['independent_result'],'v6':a['v6_result'],'metrics':m,'fallback':audit.get('allocation',{}).get('fallback_batches'),'rejected':audit.get('link',{}).get('rejected'),'sampleCount':len(samples),'advisorCount':len(adv),'batchesSha':prov['files'][a['trace_dir']+'/batches.csv']['sha256'],'timingSha':prov['files'][a['trace_dir']+'/timing.csv']['sha256']}
        require(a['result']==a['independent_result']==a['v6_result']=='PASS',id+' verdict')
        metrics.append(entry); runs[id]={'meta':entry,'samples':samples,'advisor':adv}
    require(set(runs)==set(LABELS),'Matrix mismatch')
    require(sum(x['metrics']['completed_batches'] for x in metrics)==63700,'Campaign cycle sum')
    require(sum(x['metrics']['executed_steps'] for x in metrics)==637000,'Campaign plant sum')
    require(energy['status']=='MATCHED' and close((energy['nominal_wh']-energy['adaptive_wh'])/energy['nominal_wh']*100,energy['savings_pct']), 'Energy comparison')
    return {'campaign':CAMPAIGN,'manifest':prov['original_manifest_sha256'],'fields':FIELDS,'advisorFields':ADVISOR_FIELDS,'metrics':metrics,'energy':energy,'runs':runs}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check',action='store_true'); args=parser.parse_args()
    payload=('window.STUDIO_DATA='+json.dumps(build(),separators=(',',':'),ensure_ascii=True,allow_nan=False)+';\n').encode('ascii')
    target=APP/'data.js'
    if args.check: require(target.read_bytes()==payload,'Derived presentation data mismatch')
    else: target.write_bytes(payload)
    print('PASS: 21 runs, 63,700 committed batches, 637,000 steps; source hashes, replay cross-checks, metrics, deterministic data'+(' check' if args.check else ' generated'))
if __name__=='__main__': main()
