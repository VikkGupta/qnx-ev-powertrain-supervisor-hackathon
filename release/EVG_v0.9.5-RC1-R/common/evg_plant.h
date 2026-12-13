#ifndef EVG_PLANT_H
#define EVG_PLANT_H

/*
 * EVG native C plant v0.1
 * Portable C99 numerical core. No MATLAB, Simulink, POSIX or QNX headers.
 * A successful evg_plant_step() advances exactly one 1 ms model sample.
 * DOMAIN_EXIT requires caller to stop the trajectory; no automatic recovery.
 */

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define EVG_PLANT_MODEL_VERSION "0.9.0-energy-synthetic"
#define EVG_PLANT_API_VERSION   2u
#define EVG_PLANT_SAMPLE_TIME_S 0.001
#define EVG_PLANT_PARAMETER_COUNT 56u
#define EVG_PLANT_INPUT_COUNT 5u
#define EVG_PLANT_STATE_COUNT 8u
#define EVG_PLANT_DIAGNOSTIC_COUNT 32u

/* Signed motor-shaft torque: positive propulsion, negative regeneration. */
typedef struct {
    double front_motor_torque_request_nm;
    double rear_motor_torque_request_nm;
    double steering_angle_rad;
    double road_friction_coefficient;
    double road_grade_rad;
} evg_plant_input_t;

typedef enum {
    EVG_PLANT_OK = 0u,
    EVG_PLANT_BAD_ARGUMENT = 1u,
    EVG_PLANT_NOT_INITIALIZED = 2u,
    EVG_PLANT_INVALID_PARAMETERS = 3u,
    EVG_PLANT_INVALID_STATE = 4u,
    EVG_PLANT_INVALID_INPUT = 5u,
    EVG_PLANT_NUMERIC_ERROR = 6u,
    EVG_PLANT_DOMAIN_EXIT = 7u, /* candidate outside domain; no state/tick commit */
    EVG_PLANT_ENERGY_INFEASIBLE = 8u
} evg_plant_status_t;

typedef struct {
    /* State and diagnostics describe the sample at the beginning of this tick.
       Internal context is advanced to the next sample before return. */
    double state[EVG_PLANT_STATE_COUNT];
    double diagnostic[EVG_PLANT_DIAGNOSTIC_COUNT];
    uint64_t tick_index;
    uint32_t status;
} evg_plant_output_t;

typedef struct {
    double parameter[EVG_PLANT_PARAMETER_COUNT];
    double state[EVG_PLANT_STATE_COUNT];
    uint64_t tick_index;
    uint32_t initialized;
} evg_plant_t;

/* Parameter/state ordering is identical to MATLAB v0.4 manifests. */
void evg_plant_default_parameters(double p[EVG_PLANT_PARAMETER_COUNT]);
void evg_plant_default_initial_state(double x0[EVG_PLANT_STATE_COUNT]);
int evg_plant_validate_parameters(const double p[EVG_PLANT_PARAMETER_COUNT]);
int evg_plant_validate_state(const double x[EVG_PLANT_STATE_COUNT],
                             const double p[EVG_PLANT_PARAMETER_COUNT]);
int evg_plant_init(evg_plant_t *plant,
                   const double p[EVG_PLANT_PARAMETER_COUNT],
                   const double initial_state[EVG_PLANT_STATE_COUNT]);
int evg_plant_init_default(evg_plant_t *plant);
/* Pure RHS evaluation for offline differential tests; does not advance state. */
int evg_plant_evaluate(const double state[EVG_PLANT_STATE_COUNT],
                       const evg_plant_input_t *input,
                       const double parameters[EVG_PLANT_PARAMETER_COUNT],
                       double derivative[EVG_PLANT_STATE_COUNT],
                       double diagnostic[EVG_PLANT_DIAGNOSTIC_COUNT]);
int evg_plant_step(evg_plant_t *plant,
                   const evg_plant_input_t *input,
                   evg_plant_output_t *output);
/* Simulator-only actual loss coefficients [front,rear], NULL = nominal. */
int evg_plant_step_actual(evg_plant_t *p,const evg_plant_input_t *u,evg_plant_output_t *o,const double *actual_a);
int evg_plant_get_state(const evg_plant_t *plant,
                        double state_out[EVG_PLANT_STATE_COUNT]);

/* State indices (zero-based C indices). */
enum {
    EVG_X_VX = 0, EVG_X_VY, EVG_X_YAW_RATE, EVG_X_POS_X,
    EVG_X_POS_Y, EVG_X_HEADING, EVG_X_SOC, EVG_X_BATTERY_TEMP
};

/* Diagnostic indices (zero-based; MATLAB 1-based index = C index + 1). */
enum {
    EVG_D_AX_BODY_RATE = 0, EVG_D_AY_BODY_RATE, EVG_D_YAW_ACCEL,
    EVG_D_FX_FRONT, EVG_D_FX_REAR, EVG_D_FY_FRONT_BODY, EVG_D_FY_REAR,
    EVG_D_FZ_FRONT, EVG_D_FZ_REAR, EVG_D_RHO_FRONT, EVG_D_RHO_REAR,
    EVG_D_OMEGA_FRONT, EVG_D_OMEGA_REAR, EVG_D_TORQUE_FRONT,
    EVG_D_TORQUE_REAR, EVG_D_PMECH_FRONT, EVG_D_PMECH_REAR,
    EVG_D_PDC_FRONT, EVG_D_PDC_REAR, EVG_D_PBAT_DEMAND_PRELIMIT,
    EVG_D_PBAT_TERMINAL, EVG_D_BATTERY_OCV, EVG_D_BATTERY_RESISTANCE,
    EVG_D_BATTERY_CURRENT, EVG_D_BATTERY_VTERM, EVG_D_BATTERY_LIMIT,
    EVG_D_MOTOR_LIMIT_FRONT, EVG_D_MOTOR_LIMIT_REAR, EVG_D_SOC_RATE,
    EVG_D_TEMP_RATE, EVG_D_INVALID_DOMAIN, EVG_D_UNSERVED_AUX_POWER
};

#ifdef __cplusplus
}
#endif
#endif
