import math
from .estimator import LossEstimator,CFG,BOUNDS
from .estimator_v095 import RetainedLossEstimator
from .observation import valid_current,valid_measurement
from .predictor import Predictor
from shared_model import MODEL,optimize,optimizer_class
class Supervisor:
    def __init__(self, grid=200, estimator="v094", optimizer="reference"):
        if estimator not in ("v094","v095-retain","v095-adaptive"):raise ValueError("unknown estimator")
        optimizer_class(optimizer)
        self.optimizer=optimizer
        self.estimator=estimator
        cls=LossEstimator if estimator=="v094" else RetainedLossEstimator
        self.grid=grid;self.last_source=0;self.last_model=-1;self.last_measurement=-1;self.session=None;self.bus_mean=0.;self.bus_bad=0;self.est=[];self.predictor=Predictor(CFG['demand_rate_limit_nm_s'])
        for axle in ('front','rear'):
            p=MODEL[axle+'_motor'];self.est.append(cls(p['a_w_per_nm2'],BOUNDS[axle+'_a'],p['b_w_per_rad_s'],p['c_w_per_rad_s2'],p['d_w']))
    def decide(self,o):
        if self.session is None:self.session=o['session']
        if o['session']!=self.session or o['source']<=self.last_source or o['model_ns']<=self.last_model or not valid_current(o):return 3,.5,{'state':'invalid_current'}
        self.last_source=o['source'];self.last_model=o['model_ns'];t=o['model_ns'];forecast=self.predictor.update(t,o['demand'])
        valid=valid_measurement(o,CFG['max_measurement_age_ns']) and o['measurement_ns']>self.last_measurement
        if valid:
            self.last_measurement=o['measurement_ns'];bus=o['terminal']-o['df']-o['dr']-MODEL['plant_parameters']['auxiliary_power_w']['value'] if 'auxiliary_power_w' in MODEL['plant_parameters'] else o['terminal']-o['df']-o['dr']-1500.
            self.bus_mean=.9*self.bus_mean+.1*bus
            self.bus_bad=self.bus_bad+1 if abs(self.bus_mean)>CFG['bus_bias_threshold_w'] else 0
        trusted=valid and self.bus_bad<CFG['bus_bias_samples']
        for est,keys in zip(self.est,(('tf','mf','df'),('tr','mr','dr'))):
            est.update(t,*(o[k] for k in keys)) if trusted else est.update(t)
        q=min(e.q for e in self.est) if trusted else 0.
        sn,bn,objective=optimize(o,self.grid,optimizer=self.optimizer)
        sa,ba=sn,bn
        extra={}
        if self.estimator=="v095-adaptive":
            weights=[e.q if trusted else 0. for e in self.est]
            effective=[e.nominal+w*(e.a-e.nominal) for e,w in zip(self.est,weights)]
            q=max(weights)
            if q>0 and sn==1:sa,ba,_=optimize(o,self.grid,effective,optimizer=self.optimizer)
            if sa!=1 or sn!=1:q=0.;ba=bn
            beta=ba if q>0 else bn
            extra=dict(axle_weights=weights,effective_coefficients=effective,q_semantics='max_axle_weight_not_beta_blend')
        else:
            if q>0:sa,ba,_=optimize(o,self.grid,[e.a for e in self.est],optimizer=self.optimizer)
            if sa!=1:q=0.
            beta=(1-q)*bn+q*ba
        if self.estimator!='v094':extra['estimator']=self.estimator
        return sn,beta,dict(state='adaptive' if q>0 and sn==1 else 'nominal',q=q,measurement_valid=valid,bus_mean=self.bus_mean,bus_bad=self.bus_bad,front=self.est[0].diagnostic(),rear=self.est[1].diagnostic(),nominal_beta=bn,adaptive_beta=ba,forecast=forecast,nominal_objective_w=objective,**extra)
