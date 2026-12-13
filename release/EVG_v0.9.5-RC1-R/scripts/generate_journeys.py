"""Compile reviewed JSON knots into a bounded portable C table."""
import json, pathlib, sys, math
r=pathlib.Path(__file__).resolve().parents[1]; d=json.loads((r/'config/extended_journeys.json').read_text()); dr=d['driver']
assert set(dr)=={'kp_per_s','accel_limit_mps2','decel_limit_mps2','positive_wheel_nm','negative_wheel_nm'} and all(math.isfinite(v) and v>0 for v in dr.values())
assert .15<=d['initial_soc']<=.9 and -40<=d['initial_temp_c']<=50
lines=['/* Generated from extended_journeys.json; do not edit. */','#ifndef EVG931_JOURNEY_CONFIG_H','#define EVG931_JOURNEY_CONFIG_H']
for k,v in dr.items():lines.append(f'#define EVG931_{k.upper()} {v:.17g}')
lines += [f'#define EVG931_SOC {d["initial_soc"]}',f'#define EVG931_TEMP {d["initial_temp_c"]}','typedef struct { unsigned batch; double speed,mu,grade; } knot_t;','typedef struct { unsigned batches,n; double initial_speed; const knot_t *knots; } journey_t;']
assert [s['id'] for s in d['scenarios']]==list(range(7,14))
for s in d['scenarios']:
 k=s['knots']; dur=s['duration_s']; assert isinstance(dur,int) and 1<=dur<=1800 and 2<=len(k)<=128 and k[0][0]==0 and k[-1][0]==dur and k[0][1]==s['initial_speed_mps']
 assert all(len(x)==4 and all(math.isfinite(y) for y in x) and isinstance(x[0],int) and 4<=x[1]<=45 and .05<=x[2]<=1.5 and abs(x[3])<=.15 for x in k)
 assert all(a[0]<b[0] for a,b in zip(k,k[1:]))
 lines += [f'static const knot_t k{s["id"]}[]={{']+['{'+str(t*100)+','+','.join(format(x,'.17g') for x in (v,m,g))+'},' for t,v,m,g in k]+['};']
lines+=['static const journey_t journeys[]={']+[f'{{{s["duration_s"]*100},sizeof(k{s["id"]})/sizeof(knot_t),{s["initial_speed_mps"]},k{s["id"]}}},' for s in d['scenarios']]+['};','#endif','']
p=r/'common/evg931_journey_config.h';text='\n'.join(lines)
if '--check' in sys.argv:assert p.read_text()==text,'stale journey header'
else:p.write_text(text)
