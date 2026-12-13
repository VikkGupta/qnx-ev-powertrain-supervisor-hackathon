#include "evg_measurement.h"
#include <math.h>
#include <string.h>
int evg_measurement_snapshot(const evg_plant_t *p,const evg_plant_output_t *last,int valid,const evg_battery_envelope_t *env,evg_measurement_t *m){
 static const unsigned ix[9]={EVG_D_TORQUE_FRONT,EVG_D_TORQUE_REAR,EVG_D_OMEGA_FRONT,EVG_D_OMEGA_REAR,EVG_D_PDC_FRONT,EVG_D_PDC_REAR,EVG_D_PBAT_TERMINAL,EVG_D_BATTERY_CURRENT,EVG_D_BATTERY_VTERM};unsigned i;
 if(!p||!env||!m||p->tick_index>UINT64_MAX/1000000u||!isfinite(env->discharge)||!isfinite(env->charge)||env->discharge<0||env->charge<0)return 0;
 memset(m,0,sizeof(*m));m->model_ns=p->tick_index*1000000u;m->quality=1;m->value[9]=env->discharge;m->value[10]=env->charge;
 if(!valid||!last||!p->tick_index||last->status!=EVG_PLANT_OK||last->tick_index!=p->tick_index-1)return 1;
 for(i=0;i<9;i++)if(!isfinite(last->diagnostic[ix[i]]))return 1;
 m->measurement_ns=last->tick_index*1000000u;for(i=0;i<9;i++)m->value[i]=last->diagnostic[ix[i]];m->quality=0;return 1;
}
