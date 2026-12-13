#include "evg_motor_loss.h"
#include <math.h>
int evg_motor_loss(const evg_loss_params_t *p,double t,double w,evg_motor_power_t *o){
    evg_motor_power_t v;
    if(!p||!o||!isfinite(t)||!isfinite(w)||w<0||!isfinite(p->a)||!isfinite(p->b)||!isfinite(p->c)||!isfinite(p->d)||p->a<0||p->b<0||p->c<0||p->d<0)return 0;
    v.mechanical=t*w; v.loss=p->a*t*t+p->b*fabs(w)+p->c*w*w+p->d; v.dc=v.mechanical+v.loss;
    if(!isfinite(v.mechanical)||!isfinite(v.loss)||!isfinite(v.dc))return 0;
    *o=v;return 1;
}
int evg_wheel_to_shaft(double w,double g,double e,double *t){
    double v;if(!t||!isfinite(w)||!isfinite(g)||!isfinite(e)||g<=0||e<=0||e>1)return 0;
    v=w>=0?w/(g*e):w*e/g;if(!isfinite(v))return 0;*t=v;return 1;
}
