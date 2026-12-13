#ifndef EVG_MOTOR_LOSS_H
#define EVG_MOTOR_LOSS_H
/* SI units. Pure algebraic evaluator; envelope enforcement belongs to caller. */
typedef struct { double a,b,c,d; } evg_loss_params_t;
typedef struct { double mechanical,loss,dc; } evg_motor_power_t;
int evg_motor_loss(const evg_loss_params_t *p,double torque_nm,double omega_radps,evg_motor_power_t *out);
int evg_wheel_to_shaft(double wheel_nm,double ratio,double efficiency,double *shaft_nm);
#endif
