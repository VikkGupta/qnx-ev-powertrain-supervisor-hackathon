/* v0.9.3.1 extended offline closed loop. Synthetic timestamps, NOT timing evidence.
 * Actual loss coefficients stay in simulation/evaluator; controller receives
 * a nominal-only view. Optional pipe mode asks Python only for beta. */
#include "evg_journey.h"
#include "evg_allocation.h"
#include "evg_plant_parameters.h"
#include "evg_model_config.h"
#include "evg_energy.h"
#include "evg_measurement.h"
#include "evg_dispatch.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <inttypes.h>
static int number(const char *s,unsigned max,unsigned *out){char *end;unsigned long v;if(!s||*s<'0'||*s>'9')return 0;v=strtoul(s,&end,10);if(*end||v>max)return 0;*out=(unsigned)v;return 1;}
int main(int argc,char **argv){
    unsigned sid,unc,k,i,batches;int mode;FILE *obs,*out;evg_plant_t p,view;evg_energy_t e={0};evg_guardian_t g;evg_plant_output_t last={0};evg_split_preference_t pref={EVG_PREF_ABSENT,.5};double fl=0,rl=0,max_excess=0;uint64_t shortfall=0;
    if(argc!=6||!number(argv[1],EVG931_LAST,&sid)||sid<EVG931_FIRST||!number(argv[2],EVG931_MAX_UNCERTAINTY,&unc)){fprintf(stderr,"usage: evg_journey_compare scenario(7..13) uncertainty(0..5) fixed|nominal|oracle|jev|adaptive|oracle20 observations.csv outcomes.csv\n");return 2;}
    mode=!strcmp(argv[3],"fixed")?0:!strcmp(argv[3],"nominal")?1:!strcmp(argv[3],"oracle")?2:!strcmp(argv[3],"jev")?3:!strcmp(argv[3],"adaptive")?4:!strcmp(argv[3],"oracle20")?5:-1;
    if(mode<0||!strcmp(argv[4],argv[5])||!evg931_initial(sid,&p))return 2;
    obs=fopen(argv[4],"w");out=fopen(argv[5],"w");if(!obs||!out)return 2;
    fprintf(obs,"scenario_id,sample_index,timestamp_ns,dt_s,demand_wheel_torque_nm,vehicle_speed_mps,front_motor_speed_rad_s,rear_motor_speed_rad_s,soc_fraction,pack_temp_c,mu_estimate,grade_rad,quality_flags,pf,pr,aux_power_w,measurement_valid,measurement_timestamp_ns,measured_front_nm,measured_rear_nm,measured_front_rad_s,measured_rear_rad_s,measured_front_dc_w,measured_rear_dc_w,measured_battery_terminal_w,measured_battery_current_a,measured_battery_voltage_v,battery_discharge_limit_w,battery_charge_limit_w\n");
    fprintf(out,"scenario_id,batch,model_time_end_ns,demand_nm,preferred_beta,alloc_flags,guardian_flags,command_front_nm,command_rear_nm,actual_front_nm,actual_rear_nm,actual_wheel_nm,vx_mps,position_m,soc,temp_c,chemical_j,terminal_j,discharge_j,recovered_j,front_loss_j,rear_loss_j,battery_loss_j,gear_loss_j,wheel_j,aux_j,committed_steps,shortfall_steps,max_authority_excess_nm,target_speed_mps,target_accel_mps2,mu,grade_rad,yaw_rate_rad_s,lateral_speed_mps\n");
    evg_guardian_init(&g,1);batches=evg931_batches(sid);
    for(k=0;k<batches;k++){
        evg931_drive_t d;double a[2],pf=g.previous_front_nm,pr=g.previous_rear_nm,w,actual=0;evg_allocation_t alloc;evg_guard_result_t guard;evg_guardian_time_snapshot_t t;evg_battery_envelope_t env;
        uint64_t stamp=(uint64_t)(k+1)*10000000u,prev=stamp;
        if(!evg931_drive(sid,k,&p,&d)||!evg931_truth(sid,unc,k,a)||!evg93_envelope(&p,&env)||!evg93_controller_view(&p,unc!=0,&view))goto fail;
        if(k%5==0){double wf=p.state[0]/p.parameter[P_RW]*p.parameter[P_IF],wr=p.state[0]/p.parameter[P_RW]*p.parameter[P_IR];
            fprintf(obs,"S%02u,%u,%" PRIu64 ",0.05,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,0,%.17g,%.17g,%.17g,%d,",sid,k/5,(uint64_t)k*10000000u,d.demand,p.state[0],wf,wr,p.state[6],p.state[7],d.mu,d.grade,pf,pr,p.parameter[P_PAUX],k!=0);
            if(k)fprintf(obs,"%" PRIu64 ",%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,",last.tick_index*1000000u,last.diagnostic[13],last.diagnostic[14],last.diagnostic[11],last.diagnostic[12],last.diagnostic[17],last.diagnostic[18],last.diagnostic[20],last.diagnostic[23],last.diagnostic[24]);
            else fprintf(obs,",,,,,,,,,,");
            fprintf(obs,"%.17g,%.17g\n",env.discharge,env.charge);
            if(mode==4){evg_measurement_t m;unsigned j;if(!evg_measurement_snapshot(&p,&last,k!=0,&env,&m))goto fail;
                printf("OBS94 %u %" PRIu64 " %" PRIu64 " %u %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g",k/5+1,m.model_ns,m.measurement_ns,m.quality,d.demand,p.state[0],wf,wr,p.state[6],p.state[7],d.mu,d.grade,pf,pr);
                for(j=0;j<11;j++)printf(" %.17g",m.value[j]);
                printf("\n");fflush(stdout);if(scanf("%d %lf",&pref.status,&pref.beta)!=2||!isfinite(pref.beta)||pref.beta<0||pref.beta>1||pref.status<1||pref.status>3)goto fail;
            }
            if(mode==3){printf("OBS %.17g %.17g %.17g %.17g %.17g\n",d.demand,wf,wr,p.state[6],p.state[7]);fflush(stdout);if(scanf("%d %lf",&pref.status,&pref.beta)!=2||!isfinite(pref.beta)||pref.beta<0||pref.beta>1||(pref.status!=1&&pref.status!=2))goto fail;}
        }
        if(mode==1)pref=(evg_split_preference_t){EVG_PREF_VALID,.065/(.12+.065)};
        if(mode==2||(mode==5&&k%5==0))pref=(evg_split_preference_t){EVG_PREF_VALID,a[1]/(a[0]+a[1])};
        if(!evg_guardian_make_time_snapshot(k+1,k,0,stamp,stamp,10000000,&t)||evg_allocate_guarded(&view,&g,&t,d.demand,d.mu,d.grade,&pref,&alloc,&guard)!=0)goto fail;
        for(i=0;i<10;i++){
            evg_dispatch_result_t auth;evg_plant_input_t u;
            if(!evg93_controller_view(&p,unc!=0,&view)||evg_allocation_finalize(&view,d.demand,d.mu,d.grade,pf,pr,&guard.front_nm,&guard.rear_nm,&w)!=0)goto fail;
            auth=evg_dispatch_check(&guard,&t,0,10000000,prev,1,stamp+i+1,1);prev=stamp+i+1;if(auth.stop||auth.flags)goto fail;
            if(unc&&!evg93_robust_point(&p,auth.front_nm,auth.rear_nm))goto fail;
            u=(evg_plant_input_t){auth.front_nm,auth.rear_nm,0,d.mu,d.grade};g.previous_front_nm=auth.front_nm;g.previous_rear_nm=auth.rear_nm;
            if(evg_energy_step_actual(&p,&u,&last,&e,a)!=0)goto fail;
            actual=(last.diagnostic[3]+last.diagnostic[4])*p.parameter[P_RW];
            max_excess=fmax(max_excess,fmax(0,fabs(actual)-fabs(d.demand)));
            if(!isfinite(actual)||max_excess>1e-8||actual*d.demand< -1e-8||fabs(last.diagnostic[13]-auth.front_nm)>1e-8||fabs(last.diagnostic[14]-auth.rear_nm)>1e-8)goto fail;
            if(fabs(actual-d.demand)>1e-8)shortfall++;
            fl+=(last.diagnostic[17]-last.diagnostic[15])*.001;rl+=(last.diagnostic[18]-last.diagnostic[16])*.001;
        }
        fprintf(out,"S%02u,%u,%" PRIu64 ",%.17g,%.17g,%u,%u,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%" PRIu64 ",%" PRIu64 ",%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g\n",sid,k,(uint64_t)(k+1)*10000000u,d.demand,alloc.preferred_beta,alloc.flags,guard.flags,g.previous_front_nm,g.previous_rear_nm,last.diagnostic[13],last.diagnostic[14],actual,p.state[0],p.state[3],p.state[6],p.state[7],e.chemical_j,e.terminal_j,e.discharge_j,e.recovered_j,fl,rl,e.battery_loss_j,e.gear_loss_j,e.wheel_j,e.aux_j,e.steps,shortfall,max_excess,d.target_speed,d.target_accel,d.mu,d.grade,p.state[2],p.state[1]);
    }
    if(fclose(obs)||fclose(out))return 2;
    fprintf(stderr,"PASS S%02u U%u %s: %" PRIu64 " steps, %.12g Wh, wheel %.12g J, distance %.9g m, shortfall %" PRIu64 "\n",sid,unc,argv[3],e.steps,e.chemical_j/3600,e.wheel_j,p.state[3],shortfall);return 0;
fail:fprintf(stderr,"FAIL S%02u U%u %s batch %u tick %" PRIu64 "\n",sid,unc,argv[3],k,p.tick_index);fclose(obs);fclose(out);return 1;
}
