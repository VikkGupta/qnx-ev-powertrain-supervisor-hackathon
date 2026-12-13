#include "evg_measurement.h"
#include <math.h>
#include <stdio.h>
#define T(x) do{if(!(x)){printf("FAIL line %d\n",__LINE__);return 1;}}while(0)
int main(void){
 evg_plant_t p={0};evg_plant_output_t out={0};evg_measurement_t m;evg_battery_envelope_t e={750,.02,250000,140000};unsigned i;
 T(evg_measurement_snapshot(&p,&out,0,&e,&m)&&m.quality==1&&m.model_ns==0&&m.value[9]==250000);
 p.tick_index=50;out.tick_index=49;out.status=EVG_PLANT_OK;
 for(i=0;i<EVG_PLANT_DIAGNOSTIC_COUNT;i++)out.diagnostic[i]=(double)i+100;
 T(evg_measurement_snapshot(&p,&out,1,&e,&m)&&m.quality==0&&m.model_ns==50000000&&m.measurement_ns==49000000);
 T(m.value[0]==113&&m.value[1]==114&&m.value[2]==111&&m.value[3]==112&&m.value[4]==117&&m.value[5]==118&&m.value[6]==120&&m.value[7]==123&&m.value[8]==124);
 T(m.value[9]==250000&&m.value[10]==140000);
 out.tick_index=48;T(evg_measurement_snapshot(&p,&out,1,&e,&m)&&m.quality==1);
 out.tick_index=49;out.diagnostic[EVG_D_PDC_REAR]=NAN;T(evg_measurement_snapshot(&p,&out,1,&e,&m)&&m.quality==1);
 e.charge=NAN;T(!evg_measurement_snapshot(&p,&out,1,&e,&m));puts("PASS measurement chronology, diagnostics mapping, invalid handling (7 checks)");return 0;
}
