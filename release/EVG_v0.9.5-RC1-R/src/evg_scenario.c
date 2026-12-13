#include "evg_scenario.h"
#include "evg93_scenario_config.h"
#include "evg_model_config.h"
#include "evg_plant_parameters.h"
#include "evg_motor_loss.h"
#include "evg_guardian.h"
#include <math.h>
int evg93_initial(unsigned s,evg_plant_t *p){double v[56],x[8];if(s<1||s>6||!p)return 0;evg_plant_default_parameters(v);evg_plant_default_initial_state(x);x[0]=evg93_profiles[s-1][0];x[6]=EVG93_SOC;x[7]=EVG93_TEMP;return evg_plant_init(p,v,x)==0;}
int evg93_drive(unsigned s,unsigned k,evg93_drive_t *d){unsigned j;double t;const double *v;if(s<1||s>6||k>=EVG93_BATCHES||!d)return 0;v=evg93_profiles[s-1];j=k/400;t=(k%400)/400.0;d->demand=v[1+j]+t*(v[2+j]-v[1+j]);d->mu=v[8+j]+t*(v[9+j]-v[8+j]);d->grade=v[15+j]+t*(v[16+j]-v[15+j]);return 1;}
int evg93_truth(unsigned u,unsigned k,double a[2]){const evg_loss_params_t f=EVG_LOSS_FRONT,r=EVG_LOSS_REAR;double t;if(!a||u>=EVG93_UNCERTAINTIES||k>=EVG93_BATCHES)return 0;a[0]=f.a;a[1]=r.a;if(k>=800){if(u==1)a[0]=.15;if(u==2)a[1]=.13;if(u==3)a[1]=.18;if(u==4){t=fmin(1,(k-800)/800.0);a[0]+=t*(.09-f.a);a[1]+=t*(.15-r.a);}}return a[0]>=EVG93_FMIN&&a[0]<=EVG93_FMAX&&a[1]>=EVG93_RMIN&&a[1]<=EVG93_RMAX;}
static int env_for(const evg_plant_t *p,evg_battery_envelope_t *e,double *ds,double *cs){const double *v;if(!p||!e||p->initialized!=1u||!evg_plant_validate_parameters(p->parameter)||!evg_plant_validate_state(p->state,p->parameter))return 0;v=p->parameter;evg_battery_params_t b={v[P_OCV0],v[P_OCV50],v[P_OCV100],v[P_R25],v[P_R_TEMP_COEFF],v[P_IDIS_MAX],v[P_ICHG_MAX],v[P_PDIS_MAX],v[P_PCHG_MAX]};return evg_battery_policy(p->state[6],p->state[7],v[P_SOC_MIN],v[P_SOC_MAX],v[P_T_DERATE],v[P_T_SAFE],ds,cs)==0&&evg_battery_envelope(&b,p->state[6],p->state[7],*ds,*cs,e)==0;}
int evg93_envelope(const evg_plant_t *p,evg_battery_envelope_t *e){double ds,cs;return env_for(p,e,&ds,&cs);}
int evg93_controller_view(const evg_plant_t *p,int bounded,evg_plant_t *v){double ds,cs,hi,lo;evg_battery_envelope_t e,check;const evg_loss_params_t f=EVG_LOSS_FRONT,r=EVG_LOSS_REAR;const double fc=EVG_GUARDIAN_FRONT_LIMIT_NM,rc=EVG_GUARDIAN_REAR_LIMIT_NM;if(!p||!v||p==v||p->initialized!=1u||(bounded!=0&&bounded!=1))return 0;*v=*p;if(!bounded)return 1;if(!env_for(p,&e,&ds,&cs)||ds<=0||cs<=0)return 0;
/* Reserve upper/lower uncertainty at authority caps; inverse policy scaling
 * leaves current-derived limits intact. Extra 1e-6 W numerical guard. */
hi=e.discharge-(EVG93_FMAX-f.a)*fc*fc-(EVG93_RMAX-r.a)*rc*rc-1e-6;
lo=e.charge-(f.a-EVG93_FMIN)*fc*fc-(r.a-EVG93_RMIN)*rc*rc-1e-6;
if(hi<=0||lo<=0)return 0;
v->parameter[P_PDIS_MAX]=hi/ds;v->parameter[P_PCHG_MAX]=lo/cs;
return evg93_envelope(v,&check)&&check.discharge<=hi+1e-8&&check.charge<=lo+1e-8;
}
int evg93_robust_point(const evg_plant_t *p,double tf,double tr){evg_loss_params_t f=EVG_LOSS_FRONT,r=EVG_LOSS_REAR;evg_motor_power_t a,b;evg_battery_envelope_t e;evg_battery_point_t pt;double wf,wr,aux;if(!evg93_envelope(p,&e)||!isfinite(tf)||!isfinite(tr)||fabs(tf)>EVG_GUARDIAN_FRONT_LIMIT_NM+1e-8||fabs(tr)>EVG_GUARDIAN_REAR_LIMIT_NM+1e-8)return 0;wf=p->state[0]/p->parameter[P_RW]*p->parameter[P_IF];wr=p->state[0]/p->parameter[P_RW]*p->parameter[P_IR];aux=p->parameter[P_PAUX];f.a=EVG93_FMIN;r.a=EVG93_RMIN;if(!evg_motor_loss(&f,tf,wf,&a)||!evg_motor_loss(&r,tr,wr,&b)||evg_battery_point(&e,a.dc+b.dc+aux,&pt)!=0)return 0;f.a=EVG93_FMAX;r.a=EVG93_RMAX;return evg_motor_loss(&f,tf,wf,&a)&&evg_motor_loss(&r,tr,wr,&b)&&evg_battery_point(&e,a.dc+b.dc+aux,&pt)==0;}
