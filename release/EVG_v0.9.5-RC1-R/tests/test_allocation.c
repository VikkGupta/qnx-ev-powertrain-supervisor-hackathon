#include "evg_allocation.h"
#include "evg_plant_parameters.h"
#include "evg_battery.h"
#include "evg_energy.h"
#include <stdio.h>
#include <math.h>
#include <string.h>
static unsigned count,fail;
#define CHECK(n,c) do{++count;if(!(c)){++fail;printf("FAIL %s\n",n);}else printf("PASS %s\n",n);}while(0)
static int near(double a,double b){return fabs(a-b)<=1e-7+1e-9*fabs(b);}
static int run(evg_plant_t *p,double d,double f,double r,double beta,evg_allocation_t *o){evg_split_preference_t s={EVG_PREF_VALID,beta};return evg_allocate(p,d,.95,0,f,r,&s,o);}
int main(void){
 evg_plant_t p,old;evg_allocation_t o;evg_split_preference_t pref={EVG_PREF_VALID,.25};double f,r,w,eta=9*.97;
 evg_guardian_t g;evg_guard_result_t guard;evg_guardian_time_snapshot_t time;unsigned i;
 CHECK("initialize",evg_plant_init_default(&p)==0);
 old=p;
 CHECK("wheel conversion full",run(&p,1200,80,100,.35,&o)==0&&near(o.front_nm,420/eta)&&near(o.rear_nm,780/eta)&&near(o.delivered_wheel_nm,1200));
 CHECK("pure allocation",!memcmp(&p,&old,sizeof p));
 CHECK("fallback absent",evg_allocate(&p,1200,.95,0,80,100,NULL,&o)==0&&(o.flags&EVG_ALLOC_FALLBACK)&&near(o.actual_beta,.5));
 CHECK("invalid beta fallback",run(&p,1200,80,100,NAN,&o)==0&&(o.flags&EVG_ALLOC_BAD_PREF)&&near(o.actual_beta,.5));
 CHECK("out of range fallback",run(&p,1200,80,100,1.1,&o)==0&&(o.flags&EVG_ALLOC_BAD_PREF)&&near(o.actual_beta,.5));
 pref.status=EVG_PREF_INFEASIBLE;CHECK("infeasible advice fallback",evg_allocate(&p,1200,.95,0,80,100,&pref,&o)==0&&(o.flags&EVG_ALLOC_FALLBACK)&&near(o.actual_beta,.5));
 CHECK("endpoint zero front",run(&p,500,0,80,0,&o)==0&&o.front_nm==0&&near(o.delivered_wheel_nm,500));
 CHECK("endpoint zero rear",run(&p,500,80,0,1,&o)==0&&o.rear_nm==0&&near(o.delivered_wheel_nm,500));
 CHECK("invalid demand",run(&p,NAN,0,0,.5,&o)==EVG_ALLOC_INVALID);
 CHECK("invalid history",run(&p,1000,1,-1,.5,&o)==EVG_ALLOC_INVALID);
 CHECK("invalid friction",evg_allocate(&p,1000,0,0,0,0,NULL,&o)==EVG_ALLOC_INVALID);
 CHECK("startup slew cap",run(&p,1200,0,0,.25,&o)==0&&near(o.front_nm,20)&&near(o.rear_nm,20)&&(o.flags&EVG_ALLOC_SHORTFALL));
 CHECK("coordinated transfer",run(&p,200*eta,150,50,.25,&o)==0&&near(o.front_nm,130)&&near(o.rear_nm,70)&&near(o.delivered_wheel_nm,200*eta));
 CHECK("falling demand",run(&p,40*eta,150,50,.25,&o)==0&&near(o.front_nm,10)&&near(o.rear_nm,30));
 CHECK("reverse first zero",run(&p,-1000,100,100,.5,&o)==0&&o.front_nm==0&&o.rear_nm==0&&(o.flags&EVG_ALLOC_SHORTFALL));
 CHECK("regen wheel conversion",run(&p,-900,-80,-80,.25,&o)==0&&near(o.front_nm,-225*.97/9)&&near(o.rear_nm,-675*.97/9));
 CHECK("zero demand",run(&p,0,100,100,.25,&o)==0&&o.front_nm==0&&o.rear_nm==0);
 CHECK("huge demand bounded",run(&p,1e100,150,180,.5,&o)==0&&fabs(o.front_nm)<=150+1e-8&&fabs(o.rear_nm)<=180+1e-8&&(o.flags&EVG_ALLOC_SHORTFALL));
 CHECK("asymmetric physical cap",run(&p,2000,150,180,1,&o)==0&&near(o.front_nm,150)&&near(o.delivered_wheel_nm,2000));
 p.state[0]=50;CHECK("high speed power cap",run(&p,2000,150,180,.8,&o)==0&&o.front_nm<=90000/(50/.338*9)+1e-8&&(o.flags&EVG_ALLOC_SHORTFALL));
 p.state[0]=15;CHECK("low friction cap",evg_allocate(&p,2000,.05,0,150,180,NULL,&o)==0&&near(o.delivered_wheel_nm,.05*2000*9.81*.338));
 p.state[6]=.10;CHECK("mandatory SOC inhibit",run(&p,1000,100,100,.5,&o)==0&&o.front_nm==0&&o.rear_nm==0&&(o.flags&EVG_ALLOC_INHIBIT));
 p.state[6]=.8;p.state[7]=60;CHECK("hot fixed load infeasible",run(&p,1000,100,100,.5,&o)==EVG_ALLOC_INFEASIBLE);
 p.state[7]=25;p.parameter[P_PDIS_MAX]=10000;CHECK("joint battery propulsion",run(&p,2000,150,180,.8,&o)==0&&o.terminal_w<=10000&&o.terminal_w>9999.99&&(o.flags&EVG_ALLOC_SHORTFALL));
 f=o.front_nm;r=o.rear_nm;CHECK("final physically feasible",evg_allocation_finalize(&p,2000,.95,0,150,180,&f,&r,&w)==0&&near(w,o.delivered_wheel_nm));
 p.parameter[P_PCHG_MAX]=10000;CHECK("joint battery regen",run(&p,-2000,-150,-180,.25,&o)==0&&o.terminal_w>=-10000&&o.terminal_w< -9999.99&&(o.flags&EVG_ALLOC_SHORTFALL));
 p.parameter[P_PDIS_MAX]=1;CHECK("fixed load infeasible",run(&p,2000,150,180,.5,&o)==EVG_ALLOC_INFEASIBLE);
 /* Regen may supply loads even when zero torque is not electrically feasible. */
 CHECK("regen supplies fixed load",run(&p,-100,-150,-180,.5,&o)==0&&near(o.delivered_wheel_nm,-100));
 evg_plant_init_default(&p);p.state[0]=5;p.parameter[P_PCHG_MAX]=17694.46148704637;
 CHECK("disconnected split left",run(&p,-1500,-150,-180,.35,&o)==0&&near(o.delivered_wheel_nm,-1500)&&near(o.actual_beta,311.30975925499115/1500)&&o.terminal_w>=-p.parameter[P_PCHG_MAX]);
 CHECK("disconnected split right",run(&p,-1500,-150,-180,.36,&o)==0&&near(o.delivered_wheel_nm,-1500)&&near(o.actual_beta,742.7442947990628/1500)&&o.terminal_w>=-p.parameter[P_PCHG_MAX]);
 /* Independent oracle found an edge-root coordinate-rounding defect in the
  * first build: 1.84177 Nm avoidable loss. Retain the exact reproducer. */
 evg_plant_init_default(&p);p.state[0]=31.028697128891547;p.state[6]=.3507475013939981;p.state[7]=-20.96656450285637;
 CHECK("edge root regression",evg_allocate(&p,-1757.6883484914006,1.2597206091714406,0,-98.42016930911662,-168.0270209380899,&(evg_split_preference_t){EVG_PREF_VALID,0},&o)==0&&near(o.delivered_wheel_nm,-1686.9379637486318));
 evg_plant_init_default(&p);f=151;r=0;CHECK("final rejects authority cap",evg_allocation_finalize(&p,2000,.95,0,150,0,&f,&r,&w)==EVG_ALLOC_INVALID);
 f=50;r=50;CHECK("final rejects demand excess",evg_allocation_finalize(&p,100,.95,0,50,50,&f,&r,&w)==EVG_ALLOC_INVALID);
 f=-10;r=0;CHECK("final rejects sign",evg_allocation_finalize(&p,100,.95,0,0,0,&f,&r,&w)==EVG_ALLOC_INVALID);
 f=25;r=0;CHECK("final rejects slew",evg_allocation_finalize(&p,1000,.95,0,0,0,&f,&r,&w)==EVG_ALLOC_INVALID);
 f=100;r=100;p.parameter[P_PDIS_MAX]=10000;CHECK("final only reduces physical demand",evg_allocation_finalize(&p,2000,.95,0,100,100,&f,&r,&w)==0&&f<100&&r<100);
 evg_plant_init_default(&p);evg_guardian_init(&g,1);g.previous_front_nm=150;g.previous_rear_nm=50;
 evg_guardian_make_time_snapshot(1,0,0,10000000,10000000,10000000,&time);pref=(evg_split_preference_t){EVG_PREF_VALID,.25};
 CHECK("guardian coordinated and history unchanged",evg_allocate_guarded(&p,&g,&time,200*eta,.95,0,&pref,&o,&guard)==0&&near(guard.front_nm,130)&&near(guard.rear_nm,70)&&g.previous_front_nm==150&&g.previous_rear_nm==50);
 CHECK("guardian replay rejection",evg_allocate_guarded(&p,&g,&time,200*eta,.95,0,&pref,&o,&guard)==EVG_ALLOC_INVALID);
 evg_guardian_make_time_snapshot(2,1,0,30000000,20000000,10000000,&time);
 CHECK("guardian late zero",evg_allocate_guarded(&p,&g,&time,200*eta,.95,0,&pref,&o,&guard)==0&&guard.front_nm==0&&guard.rear_nm==0&&(guard.flags&EVG_GUARD_LATE_WAKE));
 for(i=0;i<30;i++){double d;evg_allocation_demo(i*13,2,&d,&pref);if(d!=1200)break;}
 CHECK("demo schedule constant transfer demand",i==30);
 printf("%u/%u allocation assertions passed\n",count-fail,count);return fail!=0;
}
