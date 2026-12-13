"""Generate C defaults from exact shared JSON bytes; --check rejects drift."""
import hashlib,json,pathlib,sys
r=pathlib.Path(__file__).resolve().parents[1]; raw=(r/'config/model.json').read_bytes();d=json.loads(raw);p=sorted(d['plant_parameters'].values(),key=lambda x:x['index_1_based']);assert [x['index_1_based'] for x in p]==list(range(1,57))
keys=['a_w_per_nm2','b_w_per_rad_s','c_w_per_rad_s2','d_w'];
def vals(v):return ', '.join(repr(float(x)) for x in v)
s='#ifndef EVG_MODEL_CONFIG_H\n#define EVG_MODEL_CONFIG_H\n/* Generated from config/model.json; do not edit. */\n#define EVG_CONFIG_SHA256 "'+hashlib.sha256(raw).hexdigest()+'"\n#define EVG_CONFIG_ID "'+d['model_id']+'"\n#define EVG_DEFAULT_PLANT_VALUES {'+vals(x['value'] for x in p)+'}\n'
for side in ['front','rear']:s+='#define EVG_LOSS_'+side.upper()+' {'+vals(d[side+'_motor'][k] for k in keys)+'}\n'
s+='#define EVG_SOC_DIS_FULL '+repr(float(d['policy']['discharge_full_soc']))+'\n#define EVG_SOC_CHG_FULL '+repr(float(d['policy']['charge_full_soc']))+'\n#endif\n';f=r/'common/evg_model_config.h'
if '--check' in sys.argv:
 if f.read_text()!=s:raise SystemExit('Generated configuration differs')
else:f.write_text(s)
print('Configuration:',hashlib.sha256(raw).hexdigest())
