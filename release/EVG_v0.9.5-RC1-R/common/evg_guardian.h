#ifndef EVG_GUARDIAN_H
#define EVG_GUARDIAN_H
#include <stdint.h>
#include "evg_guardian_time.h"
/* Prototype engineering limits, NOT vehicle-certified limits.
 * Advisory is a restrictive pair of signed motor torque ceilings (magnitudes).
 * It may NEVER increase the baseline torque envelope. No dynamic allocation,
 * no clock reads, no I/O, no blocking, no dependence on Python.
 */
#define EVG_GUARDIAN_ADVICE_TTL_NS UINT64_C(100000000)
#define EVG_GUARDIAN_FRONT_LIMIT_NM 150.0
#define EVG_GUARDIAN_REAR_LIMIT_NM 180.0
#define EVG_GUARDIAN_RISE_PER_EXECUTED_BATCH_NM 20.0
#define EVG_GUARDIAN_SOC_LOW 0.10
#define EVG_GUARDIAN_SOC_HIGH 0.95
#define EVG_GUARDIAN_TEMP_HIGH_C 60.0

enum {
 EVG_GUARD_OK=0u, EVG_GUARD_NO_ADVICE=1u<<0,
 EVG_GUARD_STALE_ADVICE=1u<<1, EVG_GUARD_BAD_ADVICE=1u<<2,
 EVG_GUARD_REPLAY=1u<<3, EVG_GUARD_BAD_BASE=1u<<4,
 EVG_GUARD_PLANT_INHIBIT=1u<<5, EVG_GUARD_LATE_WAKE=1u<<6,
 EVG_GUARD_BAD_TIME=1u<<7
};
typedef struct {
 double front_limit_nm, rear_limit_nm; /* finite nonnegative magnitudes */
 uint64_t sequence; /* strictly increasing per sender session */
 uint64_t receipt_monotonic_ns; /* LOCAL receiver timestamp, not sender clock */
 uint32_t session; /* nonzero, changes only after explicit guardian reset */
 int present;
} evg_guard_advice_t;
typedef struct {
 double front_nm, rear_nm;
 uint32_t flags;
 int advice_applied;
} evg_guard_result_t;
typedef struct {
 double previous_front_nm, previous_rear_nm;
 uint64_t last_sequence;
 uint64_t last_receipt_ns;
 double latched_front_limit_nm, latched_rear_limit_nm;
 uint64_t last_release_slot;
 uint64_t last_wake_ns;
 uint32_t session;
 int initialized;
} evg_guardian_t;
void evg_guardian_init(evg_guardian_t *g, uint32_t session);
/* Outputs zero on any invalid mandatory input; never leaves output uninitialized.
 * Late wake: inhibit both commands for this executed batch. In diagnostic mode
 * runtime may continue; this is not a physical actuator watchdog.
 */
uint32_t evg_guardian_step(evg_guardian_t *g,
 const evg_guardian_time_snapshot_t *time,
 double request_front_nm, double request_rear_nm,
 double soc, double battery_temp_c,
 const evg_guard_advice_t *advice,
 evg_guard_result_t *result);
#endif
