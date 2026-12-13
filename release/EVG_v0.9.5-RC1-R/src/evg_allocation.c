#include "evg_allocation.h"
#include "evg_plant_parameters.h"
#include "evg_motor_loss.h"
#include "evg_battery.h"
#include "evg_power_limit.h"
#include "evg_model_config.h"
#include <math.h>
#include <string.h>

#define TOL 1e-8
/* Coordinates x,y are nonnegative axle wheel torque magnitudes. The sign and
 * conversion factors k are fixed by driver demand. P(x,y) is separable convex. */
typedef struct {
    double kf,kr,wf,wr,sign,af,ar,bf,br,c,fc,rc,d,beta,aux;
    evg_battery_envelope_t env;
    evg_loss_params_t lf,lr;
} problem_t;
typedef struct {double x,y,p;int valid;} solution_t;
static double clamp(double x,double lo,double hi){return fmin(hi,fmax(lo,x));}
static double rise_cap(double prior,double sign){
    if(prior*sign<0)return 0;
    return fabs(prior)+EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM;
}
static int prior_valid(double f,double r){return isfinite(f)&&isfinite(r)&&fabs(f)<=EVG_GUARDIAN_FRONT_LIMIT_NM&&fabs(r)<=EVG_GUARDIAN_REAR_LIMIT_NM&&!((f>0&&r<0)||(f<0&&r>0));}
static int inputs(const evg_plant_t *p,double d,double mu,double grade,double pf,double pr){
    return p&&p->initialized==1u&&isfinite(d)&&isfinite(mu)&&isfinite(grade)&&prior_valid(pf,pr)&&evg_plant_validate_parameters(p->parameter)&&evg_plant_validate_state(p->state,p->parameter)&&mu>=p->parameter[P_MU_MIN]&&mu<=p->parameter[P_MU_MAX]&&fabs(grade)<=p->parameter[P_GRADE_MAX];
}
static int inhibited(const evg_plant_t *p){return p->state[EVG_X_SOC]<=EVG_GUARDIAN_SOC_LOW||p->state[EVG_X_SOC]>=EVG_GUARDIAN_SOC_HIGH||p->state[EVG_X_BATTERY_TEMP]>=EVG_GUARDIAN_TEMP_HIGH_C;}
static int make_problem(const evg_plant_t *p,double d,double mu,double pf,double pr,double beta,problem_t *a){
    const double *v=p->parameter;double ds,cs,tf,tr;
    const evg_loss_params_t lf=EVG_LOSS_FRONT,lr=EVG_LOSS_REAR;
    evg_battery_params_t bp={v[P_OCV0],v[P_OCV50],v[P_OCV100],v[P_R25],v[P_R_TEMP_COEFF],v[P_IDIS_MAX],v[P_ICHG_MAX],v[P_PDIS_MAX],v[P_PCHG_MAX]};
    a->sign=d<0?-1:1;a->d=fabs(d);a->beta=beta;a->lf=lf;a->lr=lr;a->aux=v[P_PAUX];
    a->kf=v[P_IF]*(d<0?1/v[P_ETA_GEAR]:v[P_ETA_GEAR]);
    a->kr=v[P_IR]*(d<0?1/v[P_ETA_GEAR]:v[P_ETA_GEAR]);
    a->wf=p->state[EVG_X_VX]/v[P_RW]*v[P_IF];a->wr=p->state[EVG_X_VX]/v[P_RW]*v[P_IR];
    tf=d<0?v[P_TREGEN_F]:fmin(v[P_TPK_F],v[P_PPK_F]/fmax(a->wf,1));
    tr=d<0?v[P_TREGEN_R]:fmin(v[P_TPK_R],v[P_PPK_R]/fmax(a->wr,1));
    tf=fmin(tf,fmin(EVG_GUARDIAN_FRONT_LIMIT_NM,rise_cap(pf,a->sign)));
    tr=fmin(tr,fmin(EVG_GUARDIAN_REAR_LIMIT_NM,rise_cap(pr,a->sign)));
    a->fc=fmin(tf*a->kf,mu*v[P_M]*v[P_G]*v[P_B]/v[P_L]*v[P_RW]);
    a->rc=fmin(tr*a->kr,mu*v[P_M]*v[P_G]*v[P_A]/v[P_L]*v[P_RW]);
    if(inhibited(p))a->fc=a->rc=0;
    a->af=lf.a/a->kf/a->kf;a->ar=lr.a/a->kr/a->kr;
    a->bf=a->sign*a->wf/a->kf;a->br=a->sign*a->wr/a->kr;
    a->c=lf.b*a->wf+lf.c*a->wf*a->wf+lf.d+lr.b*a->wr+lr.c*a->wr*a->wr+lr.d+a->aux;
    if(!isfinite(a->fc)||!isfinite(a->rc)||!isfinite(a->fc+a->rc)||!isfinite(a->af)||!isfinite(a->ar)||!isfinite(a->bf)||!isfinite(a->br)||!isfinite(a->c)||a->kf<=0||a->kr<=0||!isfinite(a->kf)||!isfinite(a->kr))return 0;
    return evg_battery_policy(p->state[EVG_X_SOC],p->state[EVG_X_BATTERY_TEMP],v[P_SOC_MIN],v[P_SOC_MAX],v[P_T_DERATE],v[P_T_SAFE],&ds,&cs)==EVG_BAT_OK&&evg_battery_envelope(&bp,p->state[EVG_X_SOC],p->state[EVG_X_BATTERY_TEMP],ds,cs,&a->env)==EVG_BAT_OK;
}
static int point(const problem_t *a,double x,double y,solution_t *s){
    evg_motor_power_t f,r;evg_battery_point_t b;
    if(!isfinite(x)||!isfinite(y)||x<0||y<0||x>a->fc+TOL||y>a->rc+TOL||x+y>a->d+TOL)return 0;
    if(!evg_motor_loss(&a->lf,a->sign*x/a->kf,a->wf,&f)||!evg_motor_loss(&a->lr,a->sign*y/a->kr,a->wr,&r)||evg_battery_point(&a->env,f.dc+r.dc+a->aux,&b)!=EVG_BAT_OK)return 0;
    s->x=x;s->y=y;s->p=b.terminal;s->valid=1;return 1;
}
static double deviation(const problem_t *a,const solution_t *s){return s->x+s->y>0?fabs(s->x/(s->x+s->y)-a->beta):0;}
static void keep(const problem_t *a,solution_t *best,const solution_t *s){
    double q=s->x+s->y,bq=best->x+best->y;
    if(s->valid&&(!best->valid||q>bq+TOL||(fabs(q-bq)<=TOL&&deviation(a,s)<deviation(a,best))))*best=*s;
}
/* Search largest t on a line segment. For a fixed-q segment, t advances toward
 * preferred share; for a boundary segment, t advances toward maximum total.
 * Try direct endpoint first; if a quadratic boundary rounds outside, try both
 * adjacent representable directions (bounded), then fail conservatively. */
static void segment(const problem_t *a,double x0,double y0,double x1,double y1,solution_t *best){
    double dx=x1-x0,dy=y1-y0,t,l,r;
    double A=a->af*dx*dx+a->ar*dy*dy;
    double B=(2*a->af*x0+a->bf)*dx+(2*a->ar*y0+a->br)*dy;
    double C=(a->af*x0+a->bf)*x0+(a->ar*y0+a->br)*y0+a->c;
    solution_t s={0};unsigned i;
    if(point(a,x1,y1,&s)){keep(a,best,&s);return;}
    if(evg_power_scale(A,B,C,-a->env.charge,a->env.discharge,&t)==1){
        l=r=t;
        for(i=0;i<64;i++){
            if(point(a,x0+dx*l,y0+dy*l,&s)){keep(a,best,&s);break;}
            if(point(a,x0+dx*r,y0+dy*r,&s)){keep(a,best,&s);break;}
            l=nextafter(l,0);r=nextafter(r,1);
        }
        /* An affine coordinate can round to the same value through many ULPs
         * of t. Use bounded, tiny interior probes if direct evaluation still
         * rejects the polynomial root. Never relax the battery inequality. */
        if(i==64){double eps=1e-12;
            for(i=0;i<5;i++,eps*=10){
                l=fmax(0,t-eps);r=fmin(1,t+eps);
                if(point(a,x0+dx*l,y0+dy*l,&s)){keep(a,best,&s);break;}
                if(point(a,x0+dx*r,y0+dy*r,&s)){keep(a,best,&s);break;}
            }
        }
    }
    if(point(a,x0,y0,&s))keep(a,best,&s);
}
static void fixed_total(const problem_t *a,double q,solution_t *best){
    double lo=fmax(0,q-a->rc),hi=fmin(q,a->fc),x;
    if(lo>hi){if(lo-hi>TOL)return;lo=hi;}
    x=clamp(a->beta*q,lo,hi);
    segment(a,lo,q-lo,x,q-x,best);
    segment(a,hi,q-hi,x,q-x,best);
}
/* If requested q is impossible, maximize x+y on box clipped by demand.
 * A maximum below the demand line is either on a box edge or at a smooth
 * power-level tangent where dP/dx=dP/dy. Include the stationary point via
 * that line. No global optimum claim beyond the finite-precision model. */
static void boundary_search(const problem_t *a,solution_t *best){
    double x,y,lo,hi,slope,offset;
    segment(a,0,0,fmin(a->fc,a->d),0,best);
    segment(a,0,0,0,fmin(a->rc,a->d),best);
    if(a->fc<=a->d)segment(a,a->fc,0,a->fc,fmin(a->rc,a->d-a->fc),best);
    if(a->rc<=a->d)segment(a,0,a->rc,fmin(a->fc,a->d-a->rc),a->rc,best);
    if(a->ar>0){
        /* y=(af/ar)*x+(bf-br)/(2*ar). */
        slope=a->af/a->ar;offset=(a->bf-a->br)/(2*a->ar);
        if(slope>0&&isfinite(slope)&&isfinite(offset)){
            lo=fmax(0,-offset/slope);hi=fmin(a->fc,fmin((a->rc-offset)/slope,(a->d-offset)/(1+slope)));
            if(lo<=hi){x=lo;y=clamp(slope*x+offset,0,a->rc);segment(a,x,y,hi,clamp(slope*hi+offset,0,a->rc),best);}
        }else if(slope==0&&offset>=0&&offset<=a->rc&&offset<=a->d)segment(a,0,offset,fmin(a->fc,a->d-offset),offset,best);
    }else if(a->af>0){
        x=(a->br-a->bf)/(2*a->af);
        if(x>=0&&x<=a->fc&&x<=a->d)segment(a,x,0,x,fmin(a->rc,a->d-x),best);
    }
}
int evg_allocate(const evg_plant_t *p,double demand,double mu,double grade,double pf,double pr,const evg_split_preference_t *pref,evg_allocation_t *out){
    problem_t a;solution_t best={0},partial={0};double beta=.5,q;uint32_t flags=0;
    if(!out)return EVG_ALLOC_INVALID;
    memset(out,0,sizeof(*out));
    if(!inputs(p,demand,mu,grade,pf,pr))return EVG_ALLOC_INVALID;
    out->demand_wheel_nm=demand;out->shortfall_wheel_nm=demand;
    if(pref&&pref->status==EVG_PREF_VALID&&isfinite(pref->beta)&&pref->beta>=0&&pref->beta<=1)beta=pref->beta;
    else{flags|=EVG_ALLOC_FALLBACK;if(pref&&(pref->status==EVG_PREF_VALID||pref->status<0||pref->status>EVG_PREF_UNAVAILABLE))flags|=EVG_ALLOC_BAD_PREF;}
    if(inhibited(p))flags|=EVG_ALLOC_INHIBIT;
    out->preferred_beta=beta;out->flags=flags;
    if(!make_problem(p,demand,mu,pf,pr,beta,&a))return EVG_ALLOC_INVALID;
    q=fmin(a.d,a.fc+a.rc);
    fixed_total(&a,q,&best);
    if(!best.valid||best.x+best.y<q-TOL){
        boundary_search(&a,&best);
        if(best.valid){fixed_total(&a,best.x+best.y,&partial);keep(&a,&best,&partial);}
    }
    if(!best.valid){out->flags|=EVG_ALLOC_SHORTFALL;return EVG_ALLOC_INFEASIBLE;}
    out->front_nm=a.sign*best.x/a.kf;out->rear_nm=a.sign*best.y/a.kr;
    out->delivered_wheel_nm=a.sign*(best.x+best.y);out->shortfall_wheel_nm=demand-out->delivered_wheel_nm;
    out->actual_beta=best.x+best.y>0?best.x/(best.x+best.y):0;
    out->terminal_w=best.p;
    if(fabs(out->shortfall_wheel_nm)>TOL)out->flags|=EVG_ALLOC_SHORTFALL;
    return EVG_ALLOC_OK;
}
static int authority(const evg_plant_t *p,double d,double pf,double pr,double f,double r,double *wheel){
    const double *v=p->parameter;double sign=d<0?-1:1,k=d<0?1/v[P_ETA_GEAR]:v[P_ETA_GEAR];
    if(!isfinite(f)||!isfinite(r)||f*sign<0||r*sign<0||(d==0&&(f!=0||r!=0))||fabs(f)>EVG_GUARDIAN_FRONT_LIMIT_NM+TOL||fabs(r)>EVG_GUARDIAN_REAR_LIMIT_NM+TOL||fabs(f)>rise_cap(pf,sign)+TOL||fabs(r)>rise_cap(pr,sign)+TOL||(inhibited(p)&&(f!=0||r!=0)))return 0;
    *wheel=(f*v[P_IF]+r*v[P_IR])*k;
    return isfinite(*wheel)&&fabs(*wheel)<=fabs(d)+TOL;
}
int evg_allocation_finalize(const evg_plant_t *p,double demand,double mu,double grade,double pf,double pr,double *f,double *r,double *wheel){
    evg_plant_input_t u;double dx[8],dg[32],af,ar,actual;int rc;unsigned i;
    if(!f||!r||!wheel||!inputs(p,demand,mu,grade,pf,pr)||!authority(p,demand,pf,pr,*f,*r,&actual))return EVG_ALLOC_INVALID;
    u=(evg_plant_input_t){*f,*r,0,mu,grade};
    for(i=0;i<3;i++){
        rc=evg_plant_evaluate(p->state,&u,p->parameter,dx,dg);
        if(rc!=EVG_PLANT_OK)return rc==EVG_PLANT_ENERGY_INFEASIBLE?EVG_ALLOC_INFEASIBLE:EVG_ALLOC_INVALID;
        af=dg[EVG_D_TORQUE_FRONT];ar=dg[EVG_D_TORQUE_REAR];
        if(!authority(p,demand,pf,pr,af,ar,&actual)||fabs(af)>fabs(u.front_motor_torque_request_nm)+TOL||fabs(ar)>fabs(u.rear_motor_torque_request_nm)+TOL)return EVG_ALLOC_INVALID;
        if(fabs(af-u.front_motor_torque_request_nm)<=TOL&&fabs(ar-u.rear_motor_torque_request_nm)<=TOL){
            double delivered=(dg[EVG_D_FX_FRONT]+dg[EVG_D_FX_REAR])*p->parameter[P_RW];
            if(!isfinite(delivered)||fabs(delivered)>fabs(demand)+TOL||(demand>0&&delivered< -TOL)||(demand<0&&delivered>TOL))return EVG_ALLOC_INVALID;
            *f=u.front_motor_torque_request_nm;*r=u.rear_motor_torque_request_nm;*wheel=delivered;return EVG_ALLOC_OK;
        }
        u.front_motor_torque_request_nm=copysign(fmin(fabs(af),fabs(u.front_motor_torque_request_nm)),u.front_motor_torque_request_nm);
        u.rear_motor_torque_request_nm=copysign(fmin(fabs(ar),fabs(u.rear_motor_torque_request_nm)),u.rear_motor_torque_request_nm);
    }
    return EVG_ALLOC_INFEASIBLE;
}
int evg_allocate_guarded(const evg_plant_t *p,evg_guardian_t *g,const evg_guardian_time_snapshot_t *time,double d,double mu,double grade,const evg_split_preference_t *pref,evg_allocation_t *out,evg_guard_result_t *guard){
    int rc;double pf,pr;uint32_t flags;
    if(!p||!g||!time||!out||!guard)return EVG_ALLOC_INVALID;
    pf=g->previous_front_nm;pr=g->previous_rear_nm;
    rc=evg_allocate(p,d,mu,grade,pf,pr,pref,out);
    if(rc!=EVG_ALLOC_OK)return rc;
    flags=evg_guardian_step(g,time,out->front_nm,out->rear_nm,p->state[EVG_X_SOC],p->state[EVG_X_BATTERY_TEMP],NULL,guard);
    g->previous_front_nm=pf;g->previous_rear_nm=pr;
    if(flags&(EVG_GUARD_BAD_BASE|EVG_GUARD_BAD_TIME))return EVG_ALLOC_INVALID;
    return EVG_ALLOC_OK;
}
void evg_allocation_demo(unsigned batch,int mode,double *d,evg_split_preference_t *p){
    /* Four-second repeated pattern, identical total demand for fixed/optimal.
     * At each sign reversal the Guardian requires a zero crossing. */
    unsigned k=batch%400u;const evg_loss_params_t lf=EVG_LOSS_FRONT,lr=EVG_LOSS_REAR;
    *d=k<100?1200:k<200?1600:k<300?-900:0;
    *p=(evg_split_preference_t){EVG_PREF_ABSENT,.5};
    if(mode==1)*p=(evg_split_preference_t){EVG_PREF_VALID,lr.a/(lf.a+lr.a)};
    if(mode==2){
        *d=1200;
        *p=(evg_split_preference_t){EVG_PREF_VALID,k<100?.75:.25};
        if(k>=200&&k<300)p->status=EVG_PREF_ABSENT;
        if(k>=300)p->beta=NAN;
    }
}
