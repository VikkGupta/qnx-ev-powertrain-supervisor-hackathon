#ifndef EVG_ALLOCATION_H
#define EVG_ALLOCATION_H
#include "evg_plant.h"
#include "evg_guardian.h"
/* Offline or in-process simulated preference only. No transport/freshness authority. */
enum { EVG_PREF_ABSENT=0, EVG_PREF_VALID=1, EVG_PREF_INFEASIBLE=2, EVG_PREF_UNAVAILABLE=3 };
typedef struct { int status; double beta; } evg_split_preference_t;
enum { EVG_ALLOC_OK=0, EVG_ALLOC_INVALID=1, EVG_ALLOC_INFEASIBLE=2 };
enum { EVG_ALLOC_FALLBACK=1u, EVG_ALLOC_SHORTFALL=2u, EVG_ALLOC_INHIBIT=4u, EVG_ALLOC_BAD_PREF=8u };
typedef struct {
    double demand_wheel_nm, front_nm, rear_nm, delivered_wheel_nm, shortfall_wheel_nm;
    double preferred_beta, actual_beta, terminal_w;
    uint32_t flags;
} evg_allocation_t;
/* Pure. demand is signed aggregate wheel torque; prior is last invoked shaft command.
 * Maximize delivered magnitude, then choose nearest preferred split at that total.
 * Roundoff can conservatively reduce/reject boundary-only points. */
int evg_allocate(const evg_plant_t *p,double demand,double mu,double grade,
                 double prior_f,double prior_r,const evg_split_preference_t *pref,evg_allocation_t *out);
/* Guardian ordering state advances once; actual invocation history is left unchanged.
 * Caller performs final physical check and deadline authorization for each invocation. */
int evg_allocate_guarded(const evg_plant_t *p,evg_guardian_t *g,const evg_guardian_time_snapshot_t *time,
                         double demand,double mu,double grade,const evg_split_preference_t *pref,
                         evg_allocation_t *out,evg_guard_result_t *guard);
/* Final current-state check after Guardian. Only reductions allowed. Inputs may be
 * reduced by the physical plant evaluator; check again before accepting. No state mutation. */
int evg_allocation_finalize(const evg_plant_t *p,double demand,double mu,double grade,
                            double prior_f,double prior_r,double *front,double *rear,double *wheel);
/* Shared test/demo schedule, uses simulated preference and total wheel demand. */
void evg_allocation_demo(unsigned batch,int mode,double *demand,evg_split_preference_t *pref);
#endif
