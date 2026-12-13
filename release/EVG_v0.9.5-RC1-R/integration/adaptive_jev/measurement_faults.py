"""Experiment-only sensor boundary. No true parameters or future values supplied."""
import json,random
from collections import deque
from pathlib import Path
from .observation import MEASURED
CONFIG=json.loads((Path(__file__).resolve().parents[2]/'config/measurement_faults.json').read_text())
class SensorBoundary:
    def __init__(self, mode='M0', seed=94):
        self.cfg=CONFIG[mode]; self.rng=random.Random(seed);self.history=deque(maxlen=32);self.frozen=None;self.n=0
    def apply(self, o):
        v=dict(o);self.n+=1; c=self.cfg
        for key in ('df','dr'):
            v[key]+=self.rng.gauss(0,c.get('power_noise',0))
        v['dr']+=c.get('power_bias',0)
        for keys,setting in [(('tf','tr'),'torque_noise'),(('mf','mr'),'speed_noise')]:
            for k in keys:v[k]+=self.rng.gauss(0,c.get(setting,0))
        self.history.append(dict(v)); phase=self.n%200
        if 100<=phase<100+c.get('freeze_samples',0):
            if self.frozen is None:self.frozen={k:v[k] for k in ('df','dr')}
            v.update(self.frozen) # deceptive frozen signal; timestamp continues
        else:self.frozen=None
        delay=c.get('delay_samples',0)
        if delay:
            if len(self.history)<=delay:v['quality']|=1
            else:
                old=self.history[-1-delay];v.update({k:old[k] for k in MEASURED});v['measurement_ns']=old['measurement_ns'];v['quality']|=old['quality']
        if 100<=phase<100+c.get('missing_samples',0):return None
        if 100<=phase<100+c.get('invalid_samples',0):v['dr']=float('nan')
        return v
