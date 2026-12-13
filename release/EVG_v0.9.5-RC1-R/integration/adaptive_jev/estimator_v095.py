"""A2 retention candidate. Trust is a heuristic, not a probability.
No updates below the informative torque threshold; elapsed model time ages trust.
"""
import json, math
from .estimator import LossEstimator, CFG, ROOT
SETTINGS=json.loads((ROOT/'config/estimator_config_v095.json').read_text())

class RetainedLossEstimator(LossEstimator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.settings=dict(SETTINGS)
        self.last_informative=None
        self.excitation=0.
        self.retained_q=0.
        self.measurement_trusted=False

    def update(self,t,torque=None,speed=None,power=None):
        dt=0. if self.last is None else (t-self.last)/1e9
        if self.last is not None and dt<=0:
            self.q=0.;self.retained_q=0.;self.run=0;self.state='chronology';self.measurement_trusted=False;return
        valid=all(v is not None and math.isfinite(v) for v in (torque,speed,power))
        self.measurement_trusted=valid
        self.excitation=(torque/100.)**4 if valid else 0.
        informative=valid and abs(torque)>=self.settings['informative_torque_nm']
        half=self.settings['retention_half_life_s']
        if not informative:
            decay=2**(-dt/half)
            self.info*=decay;self.prior*=decay;self.last=t;self.run=0
            self.retained_q*=decay
            self.sigma=math.sqrt(max(self.var,self.cfg['noise_floor_w']**2)/max(self.info,1e-12))/1e4 if self.info>0 else None
            self.q=self.retained_q if valid else 0.
            if not valid:self.retained_q=0.
            self.residual=None;self.state='retained' if valid and self.q>0 else 'low_confidence';return
        # Gaps are aged by the retention policy; do not pretend missing samples are informative.
        if self.last is not None and dt>0.05:
            gap=dt-.05;decay=2**(-gap/half);self.info*=decay;self.prior*=decay;self.retained_q*=decay;self.last=t-50_000_000;self.run=0
        super().update(t,torque,speed,power)
        self.last_informative=t
        self.retained_q=self.q

    def diagnostic(self):
        d=super().diagnostic()
        d.update(excitation=self.excitation,retained_q=self.retained_q,measurement_trusted=self.measurement_trusted,
                 seconds_since_informative=None if self.last_informative is None else (self.last-self.last_informative)/1e9)
        return d
