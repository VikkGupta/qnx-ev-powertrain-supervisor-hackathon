#ifndef EVG_MEASUREMENT_H
#define EVG_MEASUREMENT_H
#include "evg_plant.h"
#include "evg_battery.h"
/* Raw simulation sensor snapshot. Current context and prior coherent pre-step
 * diagnostics have separate model timestamps. No actual coefficients. */
typedef struct {uint64_t model_ns,measurement_ns;double value[11];uint32_t quality;} evg_measurement_t;
int evg_measurement_snapshot(const evg_plant_t *p,const evg_plant_output_t *last,int valid,const evg_battery_envelope_t *env,evg_measurement_t *m);
#endif
