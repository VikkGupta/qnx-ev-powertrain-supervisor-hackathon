#ifndef EVG_POWER_LIMIT_H
#define EVG_POWER_LIMIT_H
/* Largest x in [0,1] for lo <= a*x*x+b*x+c <= hi. a>=0. Pure bounded solver.
 * 0 infeasible, 1 feasible, -1 invalid. No tolerance-based power clipping. */
int evg_power_scale(double a,double b,double c,double lo,double hi,double *x);
#endif
