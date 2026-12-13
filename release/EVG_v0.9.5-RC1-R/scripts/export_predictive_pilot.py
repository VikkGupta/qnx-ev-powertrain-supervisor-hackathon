"""Export only nominal U0, nominal analytical controller data to Person B."""
import argparse,csv,hashlib,json,pathlib,shutil
r=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('runs',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
conf=json.loads((r/'config/driving_scenarios.json').read_text());h=hashlib.sha256((r/'config/model.json').read_bytes()).hexdigest();assert h=='df0c748355970f6d7e641e910b36e78e1ba2f126a9860e6e779020f216e74449'
for suffix,filename,count in [('obs','predictive_demand_pilot.csv',480),('out','predictive_demand_pilot_outcomes.csv',2400)]:
 with (a.output/filename).open('x',newline='') as f:
  writer=None
  for i,s in enumerate(conf['scenarios'],1):
   path=a.runs/f'S{i:02}_U0_nominal_{suffix}.csv';reader=csv.DictReader(path.open());rows=list(reader);assert len(rows)==count and all(x['scenario_id']==s['id'] for x in rows)
   if writer is None:writer=csv.DictWriter(f,fieldnames=reader.fieldnames);writer.writeheader()
   writer.writerows(rows)
manifest={'simulator':'EVG v0.9.3 C plant nominal compatibility mode','model_sha256':h,'controller':'nominal analytical, no hidden uncertainty; no live JEV','timebase':'simulated model time, independently reset for each trajectory','duration_s':24,'plant_dt_s':.001,'control_dt_s':.01,'observation_dt_s':.05,'sample_count':2880,'outcome_rows':14400,'aux_power_w':1500,'random_seed':None,'randomness':'none','scenarios':[{'scenario_id':s['id'],'description':s['description'],'initial_speed_mps':s['initial_speed_mps'],'initial_soc_fraction':conf['initial_soc'],'initial_pack_temp_c':conf['initial_temp_c'],'initial_x_m':0,'initial_y_m':0,'initial_heading_rad':0,'initial_vy_mps':0,'initial_yaw_radps':0,'initial_prior_front_nm':0,'initial_prior_rear_nm':0,'evaluation_role':'holdout candidate' if i==6 else 'development','observations':480,'committed_steps':24000,'uncertainty':'U0','seed':None} for i,s in enumerate(conf['scenarios'],1)]}
(a.output/'scenario_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');shutil.copyfile(r/'config/model.json',a.output/'model.json');shutil.copyfile(r/'docs/PILOT_README_v093.md',a.output/'README.md');print('Exported 2880 nominal observations and 14400 separate outcome rows')
