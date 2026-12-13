#ifndef EVG_JOURNEY_H
#define EVG_JOURNEY_H
#include "evg_scenario.h"
#define EVG931_FIRST 7u
#define EVG931_LAST 13u
#define EVG931_MAX_UNCERTAINTY 5u
typedef struct { double target_speed, target_accel, mu, grade, demand; } evg931_drive_t;
unsigned evg931_batches(unsigned sid);
int evg931_initial(unsigned sid,evg_plant_t *p);
int evg931_drive(unsigned sid,unsigned batch,const evg_plant_t *p,evg931_drive_t *d);
int evg931_truth(unsigned sid,unsigned unc,unsigned batch,double actual[2]);
#endif
