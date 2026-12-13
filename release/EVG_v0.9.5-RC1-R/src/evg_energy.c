#include "evg_energy.h"
#include <math.h>
#include <string.h>
static int close_power(double a,double b){return isfinite(a)&&isfinite(b)&&fabs(a-b)<=1e-8+1e-9*fmax(fabs(a),fabs(b));}
int evg_energy_commit(evg_energy_t *e,double terminal,double chemical,double loss,double motor,double gear,double wheel,double aux,double dt){
    evg_energy_t n;
    if(!e||!isfinite(dt)||dt<=0||!isfinite(loss)||!isfinite(motor)||!isfinite(gear)||!isfinite(aux)||loss<0||motor<0||gear<0||aux<0||!close_power(chemical,terminal+loss)||!close_power(terminal,wheel+gear+motor+aux)||e->steps==UINT64_MAX)return 0;
    n=*e;n.terminal_j+=terminal*dt;n.chemical_j+=chemical*dt;n.discharge_j+=fmax(chemical,0)*dt;n.recovered_j+=fmax(-chemical,0)*dt;n.battery_loss_j+=loss*dt;n.motor_loss_j+=motor*dt;n.gear_loss_j+=gear*dt;n.wheel_j+=wheel*dt;n.aux_j+=aux*dt;n.steps++;
    if(!isfinite(n.terminal_j)||!isfinite(n.chemical_j)||!isfinite(n.discharge_j)||!isfinite(n.recovered_j)||!isfinite(n.battery_loss_j)||!isfinite(n.motor_loss_j)||!isfinite(n.gear_loss_j)||!isfinite(n.wheel_j)||!isfinite(n.aux_j))return 0;
    *e=n;return 1;
}
int evg_energy_step_actual(evg_plant_t *p,const evg_plant_input_t *u,evg_plant_output_t *o,evg_energy_t *e,const double *actual_a){
    evg_plant_t trial;int rc;double *d,mech,dc,wheel,aux,gear;
    if(!p||!u||!o||!e)return EVG_PLANT_BAD_ARGUMENT;
    trial=*p;rc=evg_plant_step_actual(&trial,u,o,actual_a);if(rc!=EVG_PLANT_OK)return rc;
    d=o->diagnostic;mech=d[15]+d[16];dc=d[17]+d[18];wheel=(d[3]+d[4])*o->state[EVG_X_VX];aux=p->parameter[40];gear=mech-wheel;
    /* Near-zero rounding of a physically nonnegative gear loss. */
    if(gear<0&&gear>=-1e-8)gear=0;
    if(!evg_energy_commit(e,d[20],d[21]*d[23],d[23]*d[23]*d[22],dc-mech,gear,wheel,aux,EVG_PLANT_SAMPLE_TIME_S)){
        o->status=EVG_PLANT_NUMERIC_ERROR;o->diagnostic[EVG_D_INVALID_DOMAIN]=1;return EVG_PLANT_NUMERIC_ERROR;
    }
    *p=trial;return EVG_PLANT_OK;
}

int evg_energy_step(evg_plant_t *p,const evg_plant_input_t *u,evg_plant_output_t *o,evg_energy_t *e){return evg_energy_step_actual(p,u,o,e,NULL);}
