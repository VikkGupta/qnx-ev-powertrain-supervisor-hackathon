"""Person A adapter: load authoritative shared config, keep Person B source unchanged."""
import json, sys, math
from dataclasses import replace
from protocol import ROOT, MODEL_BYTES, MODEL_HASH
sys.path.insert(0,str(ROOT/'integration/person_b'))
from scripts.jev_v09.motor_loss import MotorLossParameters, MotorLossModel
from scripts.jev_v09.battery_model import BatteryParameters, BatteryOperatingLimits, BatteryModel
from scripts.jev_v09.torque_split_optimizer import TorqueSplitOptimizer, MotorOperatingLimits, DrivetrainParameters
from jev_v095_b.optimizer import FastTorqueSplitOptimizer
OPTIMIZERS={"reference":TorqueSplitOptimizer,"fast":FastTorqueSplitOptimizer}
MODEL=json.loads(MODEL_BYTES)
P={k:v['value'] for k,v in MODEL['plant_parameters'].items()}
V=[v['value'] for v in sorted(MODEL['plant_parameters'].values(),key=lambda x:x['index_1_based'])]
ID=MODEL_HASH.hex(); PROV='EVG shared synthetic model; adapter alignment, not calibration'
MOTORS=[MotorLossModel(MotorLossParameters(**MODEL[k+'_motor'],parameter_set_id=ID,provenance=PROV)) for k in ('front','rear')]
# B API uses positive alpha times (25-T), C uses signed alpha times (T-25).
BAT=BatteryParameters(capacity_ah=V[30],ocv_soc_voltage_points=((0.,V[27]),(.5,V[28]),(1.,V[29])),resistance_ref_ohm=V[31],parameter_set_id=ID,provenance=PROV,resistance_temp_coefficient_per_c=-V[32])
DRIVE=DrivetrainParameters(V[12],V[13],V[14],V[14])
# Use existing Guardian magnitude caps in advisory search; C remains authoritative.
LIMITS=[MotorOperatingLimits(min(V[15],150.),min(V[16],150.),V[18],V[17],None),MotorOperatingLimits(min(V[21],180.),min(V[22],180.),V[24],V[23],None)]
def clip(v): return min(1.,max(0.,v))
def battery_for(soc,temp):
    if not (math.isfinite(soc) and math.isfinite(temp) and V[41]<=soc<=V[42]): raise ValueError('battery domain')
    ocv=V[27]+(V[28]-V[27])*2*soc if soc<=.5 else V[28]+(V[29]-V[28])*(2*soc-1)
    r=V[31]*(1+V[32]*(temp-25.))
    if r<=0 or not math.isfinite(r): raise ValueError('battery resistance')
    k=clip((V[44]-temp)/(V[44]-V[43])); ds=clip((soc-V[41])/(MODEL['policy']['discharge_full_soc']-V[41]))*k; cs=clip((V[42]-soc)/(V[42]-MODEL['policy']['charge_full_soc']))*k
    i=min(V[33],ocv/(2*r)); pd=min(V[35],i*(ocv-i*r))*ds; pc=min(V[36],V[34]*(ocv+V[34]*r))*cs
    return BatteryModel(BAT,BatteryOperatingLimits(V[33],V[34],pd,pc)),(ocv,r,pd,pc)
def optimizer_class(name):
    if name not in OPTIMIZERS: raise ValueError("unknown optimizer: "+str(name))
    return OPTIMIZERS[name]
def solve(o, grid=200, coefficients=None, *, optimizer="reference"):
    cls=optimizer_class(optimizer)
    if coefficients is not None and len(coefficients)!=2: raise ValueError("two motor coefficients required")
    bat,_=battery_for(o['soc'],o['temp'])
    motors=MOTORS if coefficients is None else [MotorLossModel(replace(m.parameters,a_w_per_nm2=a)) for m,a in zip(MOTORS,coefficients)]
    if coefficients is not None and len(motors)!=2: raise ValueError("two motor coefficients required")
    opt=cls(*motors,*LIMITS,DRIVE,grid,bat)
    result=opt.optimize(o['demand'],o['wf'],o['wr'],V[40],battery_soc=o['soc'],battery_temperature_c=o['temp'])
    return result
def optimize(o, grid=200, coefficients=None, *, optimizer="reference"):
    result=solve(o,grid,coefficients,optimizer=optimizer)
    if result.best_candidate is None:return 2,.5,None
    return 1,result.best_candidate.beta,result.best_candidate.battery_chemical_power_w
