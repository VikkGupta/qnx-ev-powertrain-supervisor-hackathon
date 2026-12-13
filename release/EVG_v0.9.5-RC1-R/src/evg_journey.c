#include "evg_journey.h"
#include "evg931_journey_config.h"
#include "evg_plant_parameters.h"
#include "evg93_scenario_config.h"
#include <math.h>
static double clip(double x,double lo,double hi){return fmin(hi,fmax(lo,x));}
static const journey_t *get(unsigned sid){return sid>=EVG931_FIRST&&sid<=EVG931_LAST?&journeys[sid-EVG931_FIRST]:0;}
unsigned evg931_batches(unsigned sid){const journey_t *j=get(sid);return j?j->batches:0;}
int evg931_initial(unsigned sid,evg_plant_t *p){const journey_t *j=get(sid);double v[56],x[8];if(!j||!p)return 0;evg_plant_default_parameters(v);evg_plant_default_initial_state(x);x[0]=j->initial_speed;x[6]=EVG931_SOC;x[7]=EVG931_TEMP;return evg_plant_init(p,v,x)==0;}
int evg931_drive(unsigned sid,unsigned k,const evg_plant_t *p,evg931_drive_t *d){const journey_t *j=get(sid);const double *v;double f,vx,force,acc;unsigned i;if(!j||!p||!d||k>=j->batches||p->initialized!=1u||!evg_plant_validate_state(p->state,p->parameter))return 0;v=p->parameter;vx=p->state[0];for(i=0;i+1<j->n-1&&k>=j->knots[i+1].batch;i++){}const knot_t *a=&j->knots[i],*b=&j->knots[i+1];f=(double)(k-a->batch)/(b->batch-a->batch);d->target_speed=a->speed+f*(b->speed-a->speed);d->target_accel=(b->speed-a->speed)*100/(b->batch-a->batch);d->mu=a->mu+f*(b->mu-a->mu);d->grade=a->grade+f*(b->grade-a->grade);
/* Driver feedforward only knows current reference segment slope, not future truth. */
acc=clip(d->target_accel+EVG931_KP_PER_S*(d->target_speed-vx),-EVG931_DECEL_LIMIT_MPS2,EVG931_ACCEL_LIMIT_MPS2);force=v[P_M]*acc+.5*v[P_RHO_AIR]*v[P_CDA]*vx*fabs(vx)+v[P_CRR]*v[P_M]*v[P_G]*tanh(vx/.5)+v[P_M]*v[P_G]*sin(d->grade);d->demand=clip(force*v[P_RW],-EVG931_NEGATIVE_WHEEL_NM,EVG931_POSITIVE_WHEEL_NM);return isfinite(d->demand);}
int evg931_truth(unsigned sid,unsigned u,unsigned k,double a[2]){unsigned n=evg931_batches(sid);double t,f;if(!a||!n||k>=n||u>EVG931_MAX_UNCERTAINTY)return 0;t=(double)k/n;a[0]=.12;a[1]=.065;if(t>=.2){if(u==1)a[0]=.15;if(u==2)a[1]=.13;if(u==3)a[1]=.18;if(u==4){f=clip((t-.2)/.2,0,1)*(1-clip((t-.6)/.2,0,1));a[0]-=.03*f;a[1]+=.085*f;}if(u==5){a[1]+=.115*(1-clip((t-.7)/.1,0,1));a[0]+=.03*clip((t-.4)/.1,0,1);}}return a[0]>=EVG93_FMIN&&a[0]<=EVG93_FMAX&&a[1]>=EVG93_RMIN&&a[1]<=EVG93_RMAX;}
