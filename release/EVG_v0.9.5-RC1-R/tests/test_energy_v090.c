#include "evg_energy.h"
#include "evg_motor_loss.h"
#include "evg_battery.h"
#include "evg_power_limit.h"
#include <stdio.h>
#include <math.h>
#include <string.h>
static int count,fail;
#define CHECK(n,c) do{++count;if(!(c)){++fail;printf("FAIL %s\n",n);}else printf("PASS %s\n",n);}while(0)
static int near(double a,double b){return fabs(a-b)<=1e-8+1e-9*fabs(b);}
int main(void){
 evg_loss_params_t lp={.12,.02,.001,10};evg_motor_power_t m;double x,ds,cs;evg_battery_params_t bp={620,713,806,.035,-.006,360,200,250000,140000};evg_battery_envelope_t be;evg_battery_point_t b;
 evg_plant_t p,old;evg_plant_output_t o;evg_plant_input_t u={100,100,0,.95,0};evg_energy_t e={0},before;unsigned i;
 CHECK("motor mixed terms",evg_motor_loss(&lp,50,100,&m)&&near(m.loss,322)&&near(m.dc,5322));
 CHECK("negative coefficients",!evg_motor_loss(&(evg_loss_params_t){-1,0,0,0},50,100,&m));
 CHECK("nonfinite torque",!evg_motor_loss(&lp,NAN,100,&m));
 CHECK("zero rotating",evg_motor_loss(&lp,0,100,&m)&&near(m.dc,22));
 CHECK("negative speed rejected",!evg_motor_loss(&lp,0,-1,&m));
 CHECK("battery cold",evg_battery_envelope(&bp,.25,5,1,1,&be)==0&&near(be.r,.0392));
 CHECK("battery valid",evg_battery_point(&be,10000,&b)==0&&near(b.current,15.017014283789319));
 CHECK("battery reject above limit",evg_battery_point(&be,be.discharge+1,&b)==2);
 CHECK("battery exact discharge limit",evg_battery_point(&be,be.discharge,&b)==0);
 CHECK("battery exact charge limit",evg_battery_point(&be,-be.charge,&b)==0);
 CHECK("SOC min",evg_battery_policy(.05,25,.05,.95,50,60,&ds,&cs)==0&&ds==0&&cs==1);
 CHECK("SOC discharge half",evg_battery_policy(.10,25,.05,.95,50,60,&ds,&cs)==0&&near(ds,.5));
 CHECK("SOC charge half",evg_battery_policy(.925,25,.05,.95,50,60,&ds,&cs)==0&&near(cs,.5));
 CHECK("SOC max",evg_battery_policy(.95,25,.05,.95,50,60,&ds,&cs)==0&&cs==0);
 CHECK("thermal 50",evg_battery_policy(.5,50,.05,.95,50,60,&ds,&cs)==0&&ds==1&&cs==1);
 CHECK("thermal 55",evg_battery_policy(.5,55,.05,.95,50,60,&ds,&cs)==0&&near(ds,.5)&&near(cs,.5));
 CHECK("thermal 60",evg_battery_policy(.5,60,.05,.95,50,60,&ds,&cs)==0&&ds==0&&cs==0);
 CHECK("quadratic propulsion",evg_power_scale(30000,110000,10000,-60000,80000,&x)==1&&near(x,(-11+sqrt(205.0))/6));
 CHECK("quadratic regen",evg_power_scale(30000,-140000,10000,-60000,80000,&x)==1&&near(x,(14-sqrt(112.0))/6));
 CHECK("disconnected feasible bands",evg_power_scale(100,-100,20,-1,5,&x)==1&&near(x,(1+sqrt(.4))/2));
 CHECK("vertex only",evg_power_scale(4,-4,1,0,0,&x)==1&&x==.5);
 CHECK("constant feasible",evg_power_scale(0,0,10,0,10,&x)==1&&x==1);
 CHECK("fixed load infeasible",evg_power_scale(1,1,10,0,9,&x)==0);
 CHECK("linear limit",evg_power_scale(0,100,10,0,60,&x)==1&&near(x,.5));
 CHECK("linear regen",evg_power_scale(0,-100,10,-40,60,&x)==1&&near(x,.5));
 CHECK("invalid polynomial",evg_power_scale(NAN,0,0,0,1,&x)==-1);
 CHECK("init",evg_plant_init_default(&p)==0);
 for(i=0;i<1000;i++)if(evg_energy_step(&p,&u,&o,&e)!=0)break;
 CHECK("1000 committed steps",i==1000&&e.steps==1000&&p.tick_index==1000);
 CHECK("chemical power integration",near(e.chemical_j,e.terminal_j+e.battery_loss_j)&&near(e.chemical_j,e.discharge_j-e.recovered_j));
 CHECK("whole power chain",near(e.terminal_j,e.wheel_j+e.gear_loss_j+e.motor_loss_j+e.aux_j));
 old=p;before=e;u.steering_angle_rad=.01;
 CHECK("unsupported cornering atomic",evg_energy_step(&p,&u,&o,&e)!=0&&!memcmp(&p,&old,sizeof p)&&!memcmp(&e,&before,sizeof e));
 u.steering_angle_rad=0;u.front_motor_torque_request_nm=0;u.rear_motor_torque_request_nm=0;p.state[EVG_X_BATTERY_TEMP]=60;old=p;
 CHECK("fixed load at thermal inhibit atomic",evg_energy_step(&p,&u,&o,&e)==8&&!memcmp(&p,&old,sizeof p)&&!memcmp(&e,&before,sizeof e));
 evg_plant_init_default(&p);p.parameter[35]=10000;u.front_motor_torque_request_nm=100;u.rear_motor_torque_request_nm=100;
 CHECK("actual discharge limiter",evg_energy_step(&p,&u,&o,&e)==0&&o.diagnostic[25]==1&&o.diagnostic[20]<=10000&&o.diagnostic[20]>9999.99);
 evg_plant_init_default(&p);p.parameter[36]=10000;u.front_motor_torque_request_nm=-100;u.rear_motor_torque_request_nm=-100;
 CHECK("actual charge limiter",evg_energy_step(&p,&u,&o,&e)==0&&o.diagnostic[25]==1&&o.diagnostic[20]>=-10000&&o.diagnostic[20]<-9999.99);
 old=p;before=e;u.front_motor_torque_request_nm=NAN;
 CHECK("invalid input atomic",evg_energy_step(&p,&u,&o,&e)!=0&&!memcmp(&p,&old,sizeof p)&&!memcmp(&e,&before,sizeof e));
 printf("%d/%d assertions passed\n",count-fail,count);return fail!=0;
}
