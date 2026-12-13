#ifndef EVG_SCENARIO_H
#define EVG_SCENARIO_H
#include "evg_plant.h"
#include "evg_battery.h"
#define EVG93_BATCHES 2400u
#define EVG93_SCENARIOS 6u
#define EVG93_UNCERTAINTIES 5u
typedef struct { double demand,mu,grade; } evg93_drive_t;
/* Separate APIs: drive inputs are public; actual coefficients are plant/evaluator only. */
int evg93_initial(unsigned scenario,evg_plant_t *p);
int evg93_drive(unsigned scenario,unsigned batch,evg93_drive_t *d);
int evg93_truth(unsigned uncertainty,unsigned batch,double actual[2]);
int evg93_envelope(const evg_plant_t *p,evg_battery_envelope_t *env);
/* No truth input. Makes a nominal-only state snapshot with conservative battery
 * limits. Never pass this reduced-limit copy into the actual plant. */
int evg93_controller_view(const evg_plant_t *p,int bounded,evg_plant_t *view);
int evg93_robust_point(const evg_plant_t *p,double f,double r);
#endif
