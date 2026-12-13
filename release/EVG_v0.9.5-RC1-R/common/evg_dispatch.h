#ifndef EVG_DISPATCH_H
#define EVG_DISPATCH_H
#include "evg_guardian.h"
#include <math.h>
/* Candidate approval is not dispatch authority. All times are local monotonic ns.
 * At deadline equality the cycle is expired; advice age equality is allowed.
 * Zero command on expiry is a prototype policy, NOT a vehicle safety concept.
 * No claim of atomicity with a subsequent plant call or physical actuator. */
enum { EVG_AUTH_DEADLINE=1u, EVG_AUTH_ADVICE=2u, EVG_AUTH_CLOCK=4u, EVG_AUTH_INVALID=8u };
typedef struct { double front_nm,rear_nm; uint32_t flags; int stop; } evg_dispatch_result_t;
static inline evg_dispatch_result_t evg_dispatch_check(
 const evg_guard_result_t *candidate, const evg_guardian_time_snapshot_t *t,
 uint64_t receipt, uint64_t period, uint64_t previous_check,
 int clock_ok, uint64_t now, int strict)
{
 evg_dispatch_result_t out={0.,0.,0u,0};
 if (!candidate || !t || !period || !t->release_slot ||
     !isfinite(candidate->front_nm) || !isfinite(candidate->rear_nm) ||
     (candidate->flags & (EVG_GUARD_BAD_BASE|EVG_GUARD_BAD_TIME))) {
  out.flags=EVG_AUTH_INVALID;out.stop=1;return out;
 }
 if (!clock_ok || now<t->wake_monotonic_ns || now<previous_check || now<t->scheduled_monotonic_ns) {
  out.flags=EVG_AUTH_CLOCK;out.stop=1;return out;
 }
 if (now-t->scheduled_monotonic_ns>=period) out.flags|=EVG_AUTH_DEADLINE;
 if (candidate->advice_applied && !evg_guardian_local_advice_fresh(now,receipt,EVG_GUARDIAN_ADVICE_TTL_NS)) out.flags|=EVG_AUTH_ADVICE;
 if (strict && (out.flags&EVG_AUTH_DEADLINE)) out.stop=1;
 if (!out.flags && !(candidate->flags & (EVG_GUARD_PLANT_INHIBIT|EVG_GUARD_LATE_WAKE))) {
  out.front_nm=candidate->front_nm;out.rear_nm=candidate->rear_nm;
 }
 return out;
}
#endif
