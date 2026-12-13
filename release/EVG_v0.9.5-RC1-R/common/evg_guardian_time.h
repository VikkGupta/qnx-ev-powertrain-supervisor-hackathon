#ifndef EVG_GUARDIAN_TIME_H
#define EVG_GUARDIAN_TIME_H
#include <stdint.h>
#include <stddef.h>
/* v0.6.2 pre-guardian timebase contract; NO guardian arbitration in this release.
 * Monotonic time is for local freshness. Executed integration steps determine
 * simulation time. Never use simulation time for communication expiry.
 * Cross-process timestamps are comparable ONLY when clock domain/epoch match.
 */
typedef struct {
    uint64_t release_slot;             /* 1-based absolute OS release index */
    uint64_t executed_batches;         /* increments only on completed batch */
    uint64_t skipped_slots;            /* never creates simulated plant time */
    uint64_t wake_monotonic_ns;        /* CLOCK_MONOTONIC at wake */
    uint64_t scheduled_monotonic_ns;   /* absolute release target */
    uint64_t simulated_time_ns;        /* executed_batches * 10 ms */
    uint64_t release_lateness_ns;      /* max(wake - scheduled, 0) */
    int full_period_late;              /* lateness >= period */
} evg_guardian_time_snapshot_t;

static inline int evg_guardian_make_time_snapshot(
    uint64_t release_slot, uint64_t executed_batches, uint64_t skipped_slots,
    uint64_t wake_ns, uint64_t scheduled_ns, uint64_t period_ns,
    evg_guardian_time_snapshot_t *out)
{
    uint64_t lateness;
    if (!out || !period_ns || !release_slot ||
        executed_batches > UINT64_MAX / period_ns ||
        executed_batches > release_slot - 1u ||
        skipped_slots > (release_slot - 1u) - executed_batches) return 0;
    lateness = wake_ns > scheduled_ns ? wake_ns - scheduled_ns : 0u;
    out->release_slot = release_slot;
    out->executed_batches = executed_batches;
    out->skipped_slots = skipped_slots;
    out->wake_monotonic_ns = wake_ns;
    out->scheduled_monotonic_ns = scheduled_ns;
    out->simulated_time_ns = executed_batches * period_ns;
    out->release_lateness_ns = lateness;
    out->full_period_late = lateness >= period_ns;
    return 1;
}

/* LOCAL same-clock-domain freshness: zero age is valid, future stamps rejected.
 * A remote host must NOT supply its monotonic timestamp to this function.
 * Receiver should stamp local receipt and use sequence/run identity separately.
 */
static inline int evg_guardian_local_advice_fresh(
    uint64_t now_monotonic_ns, uint64_t local_receipt_monotonic_ns,
    uint64_t max_age_ns)
{
    return now_monotonic_ns >= local_receipt_monotonic_ns &&
        now_monotonic_ns - local_receipt_monotonic_ns <= max_age_ns;
}
#endif
