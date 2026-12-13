import json,pathlib,sys
r=pathlib.Path(__file__).resolve().parents[1];d=json.loads((r/'config/driving_scenarios.json').read_text());u=json.loads((r/'config/uncertainty_bounds.json').read_text())
assert d['duration_s']==24 and d['knot_s']==4 and len(d['scenarios'])==6
lines=['/* Generated; source config/driving_scenarios.json and uncertainty_bounds.json. */','#ifndef EVG93_SCENARIO_CONFIG_H','#define EVG93_SCENARIO_CONFIG_H',f'#define EVG93_SOC {d["initial_soc"]}',f'#define EVG93_TEMP {d["initial_temp_c"]}',f'#define EVG93_FMIN {u["front_a"][0]}',f'#define EVG93_FMAX {u["front_a"][1]}',f'#define EVG93_RMIN {u["rear_a"][0]}',f'#define EVG93_RMAX {u["rear_a"][1]}','static const double evg93_profiles[6][22]={']
for s in d['scenarios']:
 vals=[s['initial_speed_mps']]+s['demand_nm']+s['mu']+s['grade'];assert len(vals)==22;lines.append('{'+','.join(map(str,vals))+'},')
lines+=['};','#endif',''];v='\n'.join(lines);p=r/'common/evg93_scenario_config.h'
if '--check' in sys.argv:
 assert p.read_text()==v,'stale scenario header'
else:p.write_text(v)
