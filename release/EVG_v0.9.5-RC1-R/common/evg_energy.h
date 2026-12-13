#ifndef EVG_ENERGY_H
#define EVG_ENERGY_H
#include "evg_plant.h"
typedef struct {double terminal_j,chemical_j,discharge_j,recovered_j,battery_loss_j,motor_loss_j,gear_loss_j,wheel_j,aux_j;uint64_t steps;} evg_energy_t;
/* Accumulator is zero-initialized by caller. Power accounting is transactional. */
int evg_energy_commit(evg_energy_t *e,double terminal,double chemical,double loss,double motor,double gear,double wheel,double aux,double dt);
int evg_energy_step(evg_plant_t *p,const evg_plant_input_t *u,evg_plant_output_t *o,evg_energy_t *e);
int evg_energy_step_actual(evg_plant_t *p,const evg_plant_input_t *u,evg_plant_output_t *o,evg_energy_t *e,const double *actual_a);
#endif
