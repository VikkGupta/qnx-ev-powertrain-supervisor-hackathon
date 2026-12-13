#ifndef EVG_SCHEDULE_H
#define EVG_SCHEDULE_H

#include <stdint.h>

/* Status codes for the checked diagnostic schedule arithmetic. */
typedef enum {
    EVG_SCHEDULE_OK = 0,
    EVG_SCHEDULE_INVALID_ARGUMENT,
    EVG_SCHEDULE_ZERO_PERIOD,
    EVG_SCHEDULE_ZERO_COUNTER_FREQUENCY,
    EVG_SCHEDULE_NON_MONOTONIC_COUNTER,
    EVG_SCHEDULE_NON_MONOTONIC_SLOT,
    EVG_SCHEDULE_ARITHMETIC_OVERFLOW,
    EVG_SCHEDULE_JITTER_OUT_OF_RANGE
} evg_schedule_status_t;

/* Convert normalized non-negative seconds/nanoseconds parts to uint64_t ns
 * without overflowing the multiplication or addition.
 */
static inline int evg_timespec_parts_to_ns(uint64_t seconds,
                                            uint64_t nanoseconds,
                                            uint64_t *timestamp_ns)
{
    const uint64_t ns_per_second = UINT64_C(1000000000);

    if (timestamp_ns == 0 || nanoseconds >= ns_per_second) {
        return 0;
    }
    if (seconds > (UINT64_MAX - nanoseconds) / ns_per_second) {
        return 0;
    }

    *timestamp_ns = seconds * ns_per_second + nanoseconds;
    return 1;
}

/* Number of absolute release instants in [next_release_ns, now_ns] that are
 * no longer usable. The interval is inclusive at both ends: if now equals
 * next_release, that release instant is already stale for a caller that has
 * finished its current batch and must not execute a back-to-back catch-up.
 * The result saturates at UINT64_MAX for the unrepresentable UINT64_MAX + 1
 * boundary case rather than wrapping to zero.
 */
static inline uint64_t evg_count_stale_release_slots(uint64_t now_ns,
                                                      uint64_t next_release_ns,
                                                      uint64_t period_ns)
{
    uint64_t quotient;

    if (period_ns == 0u || now_ns < next_release_ns) {
        return 0u;
    }

    quotient = (now_ns - next_release_ns) / period_ns;
    return (quotient == UINT64_MAX) ? UINT64_MAX : quotient + 1u;
}

/* Advance an absolute schedule deadline by slot_count periods. Returns zero
 * on invalid arguments or if either multiplication or addition would wrap.
 */
static inline int evg_advance_release_deadline(uint64_t deadline_ns,
                                                uint64_t slot_count,
                                                uint64_t period_ns,
                                                uint64_t *next_deadline_ns)
{
    uint64_t advance_ns;

    if (next_deadline_ns == 0 || period_ns == 0u) {
        return 0;
    }
    if (slot_count > UINT64_MAX / period_ns) {
        return 0;
    }

    advance_ns = slot_count * period_ns;
    if (deadline_ns > UINT64_MAX - advance_ns) {
        return 0;
    }

    *next_deadline_ns = deadline_ns + advance_ns;
    return 1;
}

/* Convert a counter interval to nanoseconds using round-to-nearest. The
 * caller must establish counter ordering before subtracting two readings.
 */
static inline evg_schedule_status_t evg_counter_delta_to_ns(uint64_t delta_counter,
                                                              uint64_t counter_frequency,
                                                              uint64_t *delta_ns)
{
    uint64_t whole_seconds;
    uint64_t remainder_cycles;
    uint64_t whole_ns;
    uint64_t fractional_ns;
    long double fraction;

    if (delta_ns == 0) {
        return EVG_SCHEDULE_INVALID_ARGUMENT;
    }
    if (counter_frequency == 0u) {
        return EVG_SCHEDULE_ZERO_COUNTER_FREQUENCY;
    }

    whole_seconds = delta_counter / counter_frequency;
    remainder_cycles = delta_counter % counter_frequency;
    if (whole_seconds > UINT64_MAX / UINT64_C(1000000000)) {
        return EVG_SCHEDULE_ARITHMETIC_OVERFLOW;
    }
    whole_ns = whole_seconds * UINT64_C(1000000000);

    /* The fractional part is strictly less than one second, so it is safe to
     * scale in floating point without risking an integer multiply overflow. */
    fraction = ((long double)remainder_cycles * 1000000000.0L) /
               (long double)counter_frequency;
    if (fraction < 0.0L || fraction > 1000000000.0L) {
        return EVG_SCHEDULE_ARITHMETIC_OVERFLOW;
    }
    fractional_ns = (uint64_t)(fraction + 0.5L);
    if (whole_ns > UINT64_MAX - fractional_ns) {
        return EVG_SCHEDULE_ARITHMETIC_OVERFLOW;
    }

    *delta_ns = whole_ns + fractional_ns;
    return EVG_SCHEDULE_OK;
}

/* Calculate slot-relative wake-to-wake jitter from two monotonically
 * increasing hardware/OS counter readings. The expected interval is the
 * number of scheduled release slots between observations times period_ns.
 * A skipped slot therefore contributes to expected separation, not jitter.
 */
static inline evg_schedule_status_t evg_calculate_interarrival_jitter_ns(
    uint64_t previous_counter,
    uint64_t current_counter,
    uint64_t counter_frequency,
    uint64_t previous_slot,
    uint64_t current_slot,
    uint64_t period_ns,
    int64_t *jitter_ns)
{
    uint64_t delta_counter;
    uint64_t actual_interval_ns;
    uint64_t slot_delta;
    uint64_t expected_interval_ns;
    evg_schedule_status_t status;

    if (jitter_ns == 0) {
        return EVG_SCHEDULE_INVALID_ARGUMENT;
    }
    if (period_ns == 0u) {
        return EVG_SCHEDULE_ZERO_PERIOD;
    }
    if (current_counter <= previous_counter) {
        return EVG_SCHEDULE_NON_MONOTONIC_COUNTER;
    }
    if (current_slot <= previous_slot) {
        return EVG_SCHEDULE_NON_MONOTONIC_SLOT;
    }

    slot_delta = current_slot - previous_slot;
    if (slot_delta > UINT64_MAX / period_ns) {
        return EVG_SCHEDULE_ARITHMETIC_OVERFLOW;
    }
    expected_interval_ns = slot_delta * period_ns;

    delta_counter = current_counter - previous_counter;
    status = evg_counter_delta_to_ns(delta_counter, counter_frequency,
                                     &actual_interval_ns);
    if (status != EVG_SCHEDULE_OK) {
        return status;
    }

    if (actual_interval_ns >= expected_interval_ns) {
        const uint64_t positive_difference = actual_interval_ns - expected_interval_ns;
        if (positive_difference > (uint64_t)INT64_MAX) {
            return EVG_SCHEDULE_JITTER_OUT_OF_RANGE;
        }
        *jitter_ns = (int64_t)positive_difference;
    } else {
        const uint64_t negative_difference = expected_interval_ns - actual_interval_ns;
        const uint64_t int64_min_magnitude = (uint64_t)INT64_MAX + 1u;
        if (negative_difference > int64_min_magnitude) {
            return EVG_SCHEDULE_JITTER_OUT_OF_RANGE;
        }
        if (negative_difference == int64_min_magnitude) {
            *jitter_ns = INT64_MIN;
        } else {
            *jitter_ns = -(int64_t)negative_difference;
        }
    }

    return EVG_SCHEDULE_OK;
}

#endif
