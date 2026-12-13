/* Offline scheduled-sequence comparison. The timestamps below are synthetic,
 * NOT QNX timing evidence. Executes the same allocator, Guardian, final check,
 * authorization gate and transactional plant as the scheduled application. */
#include "evg_allocation.h"
#include "evg_plant_parameters.h"
#include "evg_energy.h"
#include "evg_dispatch.h"
#include "evg_model_config.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

typedef struct {evg_plant_t plant;evg_energy_t energy;evg_guardian_t guardian;uint64_t shortfall,fallback,bad;double max_error;} run_t;
static int init(run_t *r){memset(r,0,sizeof(*r));evg_guardian_init(&r->guardian,1);return evg_plant_init_default(&r->plant)==0;}
static void header(FILE *f){fprintf(f,"batch,substep,mode,demand_wheel_nm,pref_status,preferred_beta,alloc_flags,guardian_flags,auth_flags,prior_front_nm,prior_rear_nm,command_front_nm,command_rear_nm,actual_front_nm,actual_rear_nm,actual_wheel_nm,shortfall_wheel_nm,actual_beta,vx_mps,soc,temp_c,terminal_w,chemical_w,net_wh,wheel_work_j\n");}
static int batch(run_t *r,unsigned k,int mode,FILE *f,double torque[10],double velocity[10]){
    evg_allocation_t a;evg_guard_result_t g;evg_guardian_time_snapshot_t t;evg_split_preference_t pref;evg_plant_output_t o;
    double pf=r->guardian.previous_front_nm,pr=r->guardian.previous_rear_nm,d,w;
    uint64_t stamp=(uint64_t)(k+1)*UINT64_C(10000000),last=stamp;unsigned i;
    evg_allocation_demo(k,mode,&d,&pref);
    if(!evg_guardian_make_time_snapshot(k+1,k,0,stamp,stamp,10000000,&t)||evg_allocate_guarded(&r->plant,&r->guardian,&t,d,.95,0,&pref,&a,&g)!=0)return 0;
    if(a.flags&EVG_ALLOC_FALLBACK)r->fallback++;
    if(a.flags&EVG_ALLOC_BAD_PREF)r->bad++;
    for(i=0;i<10;i++){
        evg_plant_input_t u;evg_dispatch_result_t auth;double actual,err,beta;
        if(evg_allocation_finalize(&r->plant,d,.95,0,pf,pr,&g.front_nm,&g.rear_nm,&w)!=0)return 0;
        auth=evg_dispatch_check(&g,&t,0,10000000,last,1,stamp+i+1,1);last=stamp+i+1;
        if(auth.stop||auth.flags)return 0;
        u=(evg_plant_input_t){auth.front_nm,auth.rear_nm,0,.95,0};
        r->guardian.previous_front_nm=u.front_motor_torque_request_nm;r->guardian.previous_rear_nm=u.rear_motor_torque_request_nm;
        if(evg_energy_step(&r->plant,&u,&o,&r->energy)!=0)return 0;
        actual=(o.diagnostic[EVG_D_FX_FRONT]+o.diagnostic[EVG_D_FX_REAR])*r->plant.parameter[P_RW];err=d-actual;
        if(!isfinite(actual)||fabs(actual)>fabs(d)+1e-8||(d>0&&actual< -1e-8)||(d<0&&actual>1e-8)||fabs(o.diagnostic[13]-auth.front_nm)>1e-8||fabs(o.diagnostic[14]-auth.rear_nm)>1e-8)return 0;
        if(fabs(err)>1e-8)r->shortfall++;
        r->max_error=fmax(r->max_error,fabs(err));torque[i]=actual;velocity[i]=r->plant.state[0];
        beta=fabs(actual)>1e-8?o.diagnostic[EVG_D_FX_FRONT]*r->plant.parameter[P_RW]/actual:0;
        fprintf(f,"%u,%u,%s,%.17g,%d,%.17g,%u,%u,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",k,i,mode==0?"fixed":mode==1?"optimized":"transition",d,pref.status,a.preferred_beta,a.flags,g.flags,auth.flags,pf,pr,auth.front_nm,auth.rear_nm,o.diagnostic[13],o.diagnostic[14],actual,err,beta,o.state[0],o.state[6],o.state[7],o.diagnostic[20],o.diagnostic[21]*o.diagnostic[23],r->energy.chemical_j/3600,r->energy.wheel_j);
    }
    return 1;
}
int main(int argc,char **argv){
    run_t r[3];double ta[10],tb[10],va[10],vb[10],dv=0,dt=0,transition_error=0,work;unsigned k,i;FILE *paired,*transition;
    if(argc!=3){fprintf(stderr,"Usage: evg_allocation_compare paired.csv transition.csv\n");return 1;}
    paired=fopen(argv[1],"w");if(!paired)return 1;transition=fopen(argv[2],"w");if(!transition){fclose(paired);return 1;}header(paired);header(transition);
    for(i=0;i<3;i++)if(!init(&r[i]))return 1;
    for(k=0;k<400;k++){
        if(!batch(&r[0],k,0,paired,ta,va)||!batch(&r[1],k,1,paired,tb,vb)){fprintf(stderr,"Paired run failed at batch %u\n",k);return 1;}
        for(i=0;i<10;i++){dv=fmax(dv,fabs(va[i]-vb[i]));dt=fmax(dt,fabs(ta[i]-tb[i]));}
        if(!batch(&r[2],k,2,transition,ta,va)){fprintf(stderr,"Transition run failed at batch %u\n",k);return 1;}
        if(k>=3)for(i=0;i<10;i++)transition_error=fmax(transition_error,fabs(ta[i]-1200));
    }
    if(fclose(paired)!=0||fclose(transition)!=0)return 1;
    work=r[0].energy.wheel_j-r[1].energy.wheel_j;
    printf("OFFLINE synthetic in-process allocation; no live JEV, no scheduler timing. Parameter SHA %s\n",EVG_CONFIG_SHA256);
    printf("Paired committed steps %llu/%llu; fixed %.12g Wh; optimized %.12g Wh; maximum speed delta %.12g m/s; torque delta %.12g Nm; wheel work difference %.12g J; shortfall steps %llu/%llu\n",(unsigned long long)r[0].energy.steps,(unsigned long long)r[1].energy.steps,r[0].energy.chemical_j/3600,r[1].energy.chemical_j/3600,dv,dt,work,(unsigned long long)r[0].shortfall,(unsigned long long)r[1].shortfall);
    printf("Transition steps %llu; fallback batches %llu; invalid preference batches %llu; post-startup torque error %.12g Nm\n",(unsigned long long)r[2].energy.steps,(unsigned long long)r[2].fallback,(unsigned long long)r[2].bad,transition_error);
    return !(r[0].energy.steps==4000&&r[1].energy.steps==4000&&r[2].energy.steps==4000&&dv<=1e-8&&dt<=1e-7&&fabs(work)<=1e-5&&r[0].shortfall==r[1].shortfall&&r[2].fallback==200&&r[2].bad==100&&transition_error<=1e-7&&r[1].energy.chemical_j<r[0].energy.chemical_j);
}
