"""Scalar normalized exponentially weighted RLS in information form.
Projection constrains the estimate, not the raw physical truth. Confidence is heuristic.
"""
import math,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CFG=json.loads((ROOT/'config/estimator_config.json').read_text())
BOUNDS=json.loads((ROOT/'config/uncertainty_bounds.json').read_text())
class LossEstimator:
    def __init__(self, nominal, bounds, b,c,d, cfg=None):
        self.cfg=dict(CFG if cfg is None else cfg);self.nominal=nominal;self.bounds=bounds;self.b=b;self.c=c;self.d=d
        self.a=nominal;self.info=0.;self.prior=0.01;self.var=self.cfg['noise_floor_w']**2;self.last=None;self.run=0;self.sign=0;self.residual=None;self.state='initializing';self.accepted=0;self.q=0.;self.sigma=None
    def age(self, t):
        if self.last is not None:
            if t<=self.last:return False
            decay=self.cfg['forgetting_factor']**((t-self.last)/50e6);self.info*=decay;self.prior*=decay
        self.last=t;return True
    def update(self, t, torque=None, speed=None, power=None):
        if not self.age(t):self.q=0.;self.state='chronology';return
        if torque is None or not all(math.isfinite(v) for v in (torque,speed,power)) or abs(torque)<self.cfg['minimum_torque_nm']:
            self.q=0.;self.state='low_confidence';self.run=0;return
        x=(torque/100.)**2;y=power-torque*speed-self.b*abs(speed)-self.c*speed**2-self.d
        r=y-x*self.a*1e4;self.residual=r
        threshold=max(self.cfg['outlier_floor_w'],4*math.sqrt(self.var));sign=1 if r>0 else -1
        if abs(r)>threshold:
            self.run=self.run+1 if sign==self.sign else 1;self.sign=sign
            if self.run<self.cfg['change_confirm_samples']:
                self.q=0.;self.state='discrepancy';return
            weight=min(1.,threshold/abs(r));self.state='discrepancy'
        else:
            weight=1.;self.run=0;self.state='tracking'
        old=self.info+self.prior;new=old+weight*x*x
        if new<=0:return
        self.a=max(self.bounds[0],min(self.bounds[1],self.a+weight*x*r/new/1e4))
        self.info+=weight*x*x;self.accepted+=1
        self.var=.95*self.var+.05*min(r*r,threshold**2)
        self.sigma=math.sqrt(max(self.var,self.cfg['noise_floor_w']**2)/max(self.info,1e-12))/1e4
        lo=self.cfg['sigma_full_w_per_nm2'];hi=self.cfg['sigma_abstain_w_per_nm2']
        self.q=min(1.,self.info/self.cfg['information_full'])*max(0.,min(1.,(hi-self.sigma)/(hi-lo)))
        if self.state=='discrepancy':self.q*=.5
        if self.q<.1:self.state='low_confidence'
    def diagnostic(self):return {k:getattr(self,k) for k in ('a','info','sigma','q','residual','state','accepted')}
