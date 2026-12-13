#include "evg_battery.h"
#include "evg_model_config.h"
#include <math.h>
static double clip(double x){return fmin(1.0,fmax(0.0,x));}
int evg_battery_policy(double z,double t,double lo,double hi,double td,double ts,double *ds,double *cs){
    double k;
    if(!ds||!cs||!isfinite(z)||!isfinite(t)||!isfinite(lo)||!isfinite(hi)||!isfinite(td)||!isfinite(ts)||lo<0||lo>=EVG_SOC_DIS_FULL||hi<=EVG_SOC_CHG_FULL||hi>1||td>=ts||z<lo||z>hi)return EVG_BAT_INVALID;
    k=clip((ts-t)/(ts-td)); *ds=clip((z-lo)/(EVG_SOC_DIS_FULL-lo))*k;*cs=clip((hi-z)/(hi-EVG_SOC_CHG_FULL))*k;return EVG_BAT_OK;
}
int evg_battery_envelope(const evg_battery_params_t *p,double z,double t,double ds,double cs,evg_battery_envelope_t *out){
    evg_battery_envelope_t e;double i,dc,cc;
    if(!p||!out||!isfinite(z)||!isfinite(t)||!isfinite(ds)||!isfinite(cs)||z<0||z>1||ds<0||ds>1||cs<0||cs>1||!isfinite(p->ocv0)||!isfinite(p->ocv50)||!isfinite(p->ocv100)||p->ocv0<=0||p->ocv50<p->ocv0||p->ocv100<p->ocv50||!isfinite(p->r25)||p->r25<=0||!isfinite(p->alpha)||!isfinite(p->id)||!isfinite(p->ic)||!isfinite(p->pd)||!isfinite(p->pc)||p->id<0||p->ic<0||p->pd<0||p->pc<0)return EVG_BAT_INVALID;
    e.ocv=z<=.5?p->ocv0+(p->ocv50-p->ocv0)*(2*z):p->ocv50+(p->ocv100-p->ocv50)*(2*z-1);
    e.r=p->r25*(1+p->alpha*(t-25)); if(!isfinite(e.r)||e.r<=0)return EVG_BAT_INVALID;
    i=fmin(p->id,e.ocv/(2*e.r)); dc=i*(e.ocv-i*e.r);cc=p->ic*(e.ocv+p->ic*e.r);
    if(!isfinite(dc)||!isfinite(cc)||dc<0||cc<0)return EVG_BAT_INVALID;
    e.discharge=fmin(p->pd,dc)*ds;e.charge=fmin(p->pc,cc)*cs;
    *out=e;return EVG_BAT_OK;
}
int evg_battery_point(const evg_battery_envelope_t *e,double p,evg_battery_point_t *out){
    evg_battery_point_t v;double den;
    if(!e||!out||!isfinite(p)||!isfinite(e->ocv)||!isfinite(e->r)||!isfinite(e->discharge)||!isfinite(e->charge)||e->ocv<=0||e->r<=0||e->discharge<0||e->charge<0)return EVG_BAT_INVALID;
    if(p>e->discharge||p< -e->charge)return EVG_BAT_INFEASIBLE;
    v.discriminant=e->ocv*e->ocv-4*e->r*p;
    if(!isfinite(v.discriminant))return EVG_BAT_INVALID;
    if(v.discriminant<0)return EVG_BAT_INFEASIBLE;
    den=e->ocv+sqrt(v.discriminant);v.current=2*p/den;v.voltage=e->ocv-v.current*e->r;v.terminal=p;v.chemical=e->ocv*v.current;v.loss=v.current*v.current*e->r;
    if(!isfinite(v.current)||!isfinite(v.voltage)||v.voltage<=0||!isfinite(v.chemical)||!isfinite(v.loss))return EVG_BAT_INVALID;
    *out=v;return EVG_BAT_OK;
}
