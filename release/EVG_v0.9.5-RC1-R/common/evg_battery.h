#ifndef EVG_BATTERY_H
#define EVG_BATTERY_H
/* Signed alpha in R=R25*(1+alpha*(temp-25)). All limits are positive magnitudes. */
typedef struct {double ocv0,ocv50,ocv100,r25,alpha,id,ic,pd,pc;} evg_battery_params_t;
typedef struct {double ocv,r,discharge,charge;} evg_battery_envelope_t;
typedef struct {double current,voltage,terminal,chemical,loss,discriminant;} evg_battery_point_t;
enum {EVG_BAT_OK=0,EVG_BAT_INVALID=1,EVG_BAT_INFEASIBLE=2};
/* Policy scales in [0,1] applied to terminal power envelope, not current limits. */
int evg_battery_envelope(const evg_battery_params_t *p,double soc,double temp,double dis_scale,double chg_scale,evg_battery_envelope_t *out);
int evg_battery_point(const evg_battery_envelope_t *e,double demand,evg_battery_point_t *out);
int evg_battery_policy(double soc,double temp,double socmin,double socmax,double tderate,double tsafe,double *dis_scale,double *chg_scale);
#endif
