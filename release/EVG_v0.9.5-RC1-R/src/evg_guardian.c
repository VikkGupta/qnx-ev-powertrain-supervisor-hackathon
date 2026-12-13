#include "evg_guardian.h"
#include <math.h>
#include <string.h>
static double clip(double x, double lo, double hi) {
 return x < lo ? lo : (x > hi ? hi : x);
}
static double limit_rise(double requested, double previous) {
 /* Zero and sign reversal immediately remove the previous propulsion
  * command; opposite-sign torque is ramped from zero on later batches. */
 if (requested == 0.0) return 0.0;
 if ((requested < 0.0 && previous > 0.0) ||
     (requested > 0.0 && previous < 0.0)) return 0.0;
 /* Only increases in magnitude are limited. Decreases are immediate. */
 if (fabs(requested) > fabs(previous) + EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM)
  return copysign(fabs(previous) + EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM, requested);
 return requested;
}
void evg_guardian_init(evg_guardian_t *g, uint32_t session) {
 if (!g) return;
 memset(g, 0, sizeof(*g));
 g->session=session;
 g->initialized=(session!=0u);
}
uint32_t evg_guardian_step(evg_guardian_t *g,
 const evg_guardian_time_snapshot_t *time,
 double request_front_nm, double request_rear_nm,
 double soc, double battery_temp_c,
 const evg_guard_advice_t *advice,
 evg_guard_result_t *result) {
 double front_cap=EVG_GUARDIAN_FRONT_LIMIT_NM;
 double rear_cap=EVG_GUARDIAN_REAR_LIMIT_NM;
 double f=0.0, r=0.0;
 uint32_t flags=0u;
 if (!result) return EVG_GUARD_BAD_BASE;
 result->front_nm=0.0; result->rear_nm=0.0;
 result->flags=EVG_GUARD_BAD_BASE; result->advice_applied=0;
 if (!g || !g->initialized || !time || !time->release_slot ||
     time->release_slot<=g->last_release_slot ||
     (g->last_release_slot && time->wake_monotonic_ns<g->last_wake_ns) ||
     time->executed_batches>time->release_slot-1u ||
     time->skipped_slots>time->release_slot-1u-time->executed_batches) {
  result->flags=EVG_GUARD_BAD_BASE | EVG_GUARD_BAD_TIME;
  if (g) { g->previous_front_nm=0.0; g->previous_rear_nm=0.0; }
  return result->flags;
 }
 if (!isfinite(request_front_nm) || !isfinite(request_rear_nm) ||
     !isfinite(soc) || !isfinite(battery_temp_c) ||
     soc<0.0 || soc>1.0) {
  result->flags=EVG_GUARD_BAD_BASE;
  if (g) { g->previous_front_nm=0.0; g->previous_rear_nm=0.0; }
  return result->flags;
 }
 g->last_release_slot=time->release_slot;
 g->last_wake_ns=time->wake_monotonic_ns;
 if (time->full_period_late) flags |= EVG_GUARD_LATE_WAKE;
 if (soc<=EVG_GUARDIAN_SOC_LOW || soc>=EVG_GUARDIAN_SOC_HIGH ||
     battery_temp_c>=EVG_GUARDIAN_TEMP_HIGH_C) flags |= EVG_GUARD_PLANT_INHIBIT;
 if (!advice || !advice->present) flags |= EVG_GUARD_NO_ADVICE;
 else if (advice->session!=g->session || advice->sequence==0u ||
          advice->sequence<g->last_sequence) flags |= EVG_GUARD_REPLAY;
 else if (!isfinite(advice->front_limit_nm) || !isfinite(advice->rear_limit_nm) ||
          advice->front_limit_nm<0.0 || advice->rear_limit_nm<0.0)
  flags |= EVG_GUARD_BAD_ADVICE;
 else if (advice->sequence==g->last_sequence &&
          (advice->receipt_monotonic_ns!=g->last_receipt_ns ||
           advice->front_limit_nm!=g->latched_front_limit_nm ||
           advice->rear_limit_nm!=g->latched_rear_limit_nm))
  flags |= EVG_GUARD_REPLAY;
 else if (advice->sequence>g->last_sequence &&
          advice->receipt_monotonic_ns<g->last_receipt_ns)
  flags |= EVG_GUARD_REPLAY;
 else if (!evg_guardian_local_advice_fresh(time->wake_monotonic_ns,
       advice->receipt_monotonic_ns, EVG_GUARDIAN_ADVICE_TTL_NS))
  flags |= EVG_GUARD_STALE_ADVICE;
 else {
  /* Same sequence may be reused while fresh, but cannot change limits.
   * For safety, receiver must latch immutable advice per sequence; external
   * interface is NOT implemented in this release. */
  if (advice->sequence>g->last_sequence) {
   g->last_sequence=advice->sequence;
   g->last_receipt_ns=advice->receipt_monotonic_ns;
   g->latched_front_limit_nm=advice->front_limit_nm;
   g->latched_rear_limit_nm=advice->rear_limit_nm;
  }
  front_cap=fmin(front_cap, advice->front_limit_nm);
  rear_cap=fmin(rear_cap, advice->rear_limit_nm);
  result->advice_applied=1;
 }
 if (!(flags & (EVG_GUARD_LATE_WAKE|EVG_GUARD_PLANT_INHIBIT))) {
  f=clip(request_front_nm,-front_cap,front_cap);
  r=clip(request_rear_nm,-rear_cap,rear_cap);
  /* Magnitude rise only; no catch-up on missed slots. */
  f=limit_rise(f,g->previous_front_nm);
  r=limit_rise(r,g->previous_rear_nm);
  f=clip(f,-front_cap,front_cap);
  r=clip(r,-rear_cap,rear_cap);
 }
 g->previous_front_nm=f; g->previous_rear_nm=r;
 result->front_nm=f; result->rear_nm=r; result->flags=flags;
 return flags;
}
