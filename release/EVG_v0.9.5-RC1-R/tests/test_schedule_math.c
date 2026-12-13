#include <stdint.h>
#include <stdio.h>

#include "evg_schedule.h"

static unsigned g_pass = 0u;
static unsigned g_fail = 0u;

static void check_u64(const char *name, uint64_t actual, uint64_t expected)
{
    if (actual == expected) {
        ++g_pass;
    } else {
        ++g_fail;
        printf("FAIL: %s: actual=%llu expected=%llu\n", name,
               (unsigned long long)actual, (unsigned long long)expected);
    }
}

static void check_i64(const char *name, int64_t actual, int64_t expected)
{
    if (actual == expected) {
        ++g_pass;
    } else {
        ++g_fail;
        printf("FAIL: %s: actual=%lld expected=%lld\n", name,
               (long long)actual, (long long)expected);
    }
}

static void check_status(const char *name,
                         evg_schedule_status_t actual,
                         evg_schedule_status_t expected)
{
    if (actual == expected) {
        ++g_pass;
    } else {
        ++g_fail;
        printf("FAIL: %s: status=%d expected=%d\n", name,
               (int)actual, (int)expected);
    }
}

static void check_true(const char *name, int condition)
{
    if (condition) {
        ++g_pass;
    } else {
        ++g_fail;
        printf("FAIL: %s\n", name);
    }
}

static void check_jitter(const char *name,
                         uint64_t previous_counter,
                         uint64_t current_counter,
                         uint64_t counter_frequency,
                         uint64_t previous_slot,
                         uint64_t current_slot,
                         uint64_t period_ns,
                         evg_schedule_status_t expected_status,
                         int64_t expected_jitter_ns)
{
    int64_t actual_jitter_ns = 0;
    const evg_schedule_status_t status = evg_calculate_interarrival_jitter_ns(
        previous_counter, current_counter, counter_frequency,
        previous_slot, current_slot, period_ns, &actual_jitter_ns);

    check_status(name, status, expected_status);
    if (status == EVG_SCHEDULE_OK) {
        check_i64(name, actual_jitter_ns, expected_jitter_ns);
    }
}

int main(void)
{
    const uint64_t period = UINT64_C(10000000);
    const uint64_t counter_frequency = UINT64_C(1000000000);
    uint64_t deadline = 0u;
    uint64_t converted_ns = 0u;

    /* Checked CLOCK_MONOTONIC timespec conversion boundaries. */
    check_true("timespec zero converts",
               evg_timespec_parts_to_ns(0u, 0u, &converted_ns));
    check_u64("timespec zero result", converted_ns, 0u);
    check_true("timespec one second plus nanoseconds converts",
               evg_timespec_parts_to_ns(1u, UINT64_C(999999999), &converted_ns));
    check_u64("timespec one second result", converted_ns, UINT64_C(1999999999));
    check_true("timespec exact UINT64_MAX boundary converts",
               evg_timespec_parts_to_ns(UINT64_MAX / UINT64_C(1000000000),
                                        UINT64_MAX % UINT64_C(1000000000), &converted_ns));
    check_u64("timespec exact UINT64_MAX result", converted_ns, UINT64_MAX);
    check_true("timespec rejects non-normalized nanoseconds",
               !evg_timespec_parts_to_ns(0u, UINT64_C(1000000000), &converted_ns));
    check_true("timespec rejects seconds overflow",
               !evg_timespec_parts_to_ns(UINT64_MAX / UINT64_C(1000000000) + 1u,
                                         0u, &converted_ns));
    check_true("timespec rejects null output",
               !evg_timespec_parts_to_ns(0u, 0u, 0));

    /* Inclusive stale-slot boundaries: before, exact, after and multi-period. */
    check_u64("stale before release",
              evg_count_stale_release_slots(UINT64_C(49999999), UINT64_C(50000000), period), 0u);
    check_u64("stale exactly at release",
              evg_count_stale_release_slots(UINT64_C(50000000), UINT64_C(50000000), period), 1u);
    check_u64("stale just after release",
              evg_count_stale_release_slots(UINT64_C(50000001), UINT64_C(50000000), period), 1u);
    check_u64("stale before next boundary",
              evg_count_stale_release_slots(UINT64_C(59999999), UINT64_C(50000000), period), 1u);
    check_u64("stale exactly at second boundary",
              evg_count_stale_release_slots(UINT64_C(60000000), UINT64_C(50000000), period), 2u);
    check_u64("stale across multiple periods",
              evg_count_stale_release_slots(UINT64_C(70000000), UINT64_C(50000000), period), 3u);
    check_u64("stale zero period",
              evg_count_stale_release_slots(UINT64_C(50000000), UINT64_C(50000000), 0u), 0u);
    check_u64("stale count saturates at UINT64_MAX",
              evg_count_stale_release_slots(UINT64_MAX, 0u, 1u), UINT64_MAX);

    /* Safe absolute-deadline advancement. */
    check_true("advance one period",
               evg_advance_release_deadline(UINT64_C(50000000), 1u, period, &deadline));
    check_u64("advance one period result", deadline, UINT64_C(60000000));
    check_true("advance zero periods",
               evg_advance_release_deadline(UINT64_C(50000000), 0u, period, &deadline));
    check_u64("advance zero periods result", deadline, UINT64_C(50000000));
    check_true("advance rejects multiplication overflow",
               !evg_advance_release_deadline(0u, UINT64_MAX, 2u, &deadline));
    check_true("advance exact UINT64_MAX boundary",
               evg_advance_release_deadline(UINT64_MAX - 10u, 1u, 10u, &deadline));
    check_u64("advance exact UINT64_MAX result", deadline, UINT64_MAX);
    check_true("advance rejects addition overflow",
               !evg_advance_release_deadline(UINT64_MAX - 5u, 1u, 10u, &deadline));
    check_true("advance rejects zero period",
               !evg_advance_release_deadline(0u, 1u, 0u, &deadline));
    check_true("advance rejects null output",
               !evg_advance_release_deadline(0u, 1u, 1u, 0));

    /* Consecutive slots, one skipped slot, and multiple consecutive skips. */
    check_jitter("consecutive slots, zero jitter",
                 UINT64_C(1000000000), UINT64_C(1010000000), counter_frequency,
                 100u, 101u, period, EVG_SCHEDULE_OK, 0);
    check_jitter("one skipped slot, zero jitter",
                 UINT64_C(1000000000), UINT64_C(1020000000), counter_frequency,
                 100u, 102u, period, EVG_SCHEDULE_OK, 0);
    check_jitter("three skipped slots, zero jitter",
                 UINT64_C(1000000000), UINT64_C(1040000000), counter_frequency,
                 5u, 9u, period, EVG_SCHEDULE_OK, 0);

    /* Positive and negative deviations, including exact period boundaries. */
    check_jitter("positive 250 us deviation",
                 UINT64_C(1000000000), UINT64_C(1010250000), counter_frequency,
                 1u, 2u, period, EVG_SCHEDULE_OK, INT64_C(250000));
    check_jitter("negative 250 us deviation",
                 UINT64_C(1000000000), UINT64_C(1009750000), counter_frequency,
                 1u, 2u, period, EVG_SCHEDULE_OK, -INT64_C(250000));
    check_jitter("exact interval boundary",
                 UINT64_C(1000000000), UINT64_C(1010000000), counter_frequency,
                 7u, 8u, period, EVG_SCHEDULE_OK, 0);

    /* Timestamp/counter and slot ordering errors must not be accepted. */
    check_jitter("repeated counter timestamp",
                 100u, 100u, counter_frequency, 1u, 2u, period,
                 EVG_SCHEDULE_NON_MONOTONIC_COUNTER, 0);
    check_jitter("backwards counter timestamp",
                 101u, 100u, counter_frequency, 1u, 2u, period,
                 EVG_SCHEDULE_NON_MONOTONIC_COUNTER, 0);
    check_jitter("counter wraparound",
                 UINT64_MAX - 2u, 1u, counter_frequency, 1u, 2u, period,
                 EVG_SCHEDULE_NON_MONOTONIC_COUNTER, 0);
    check_jitter("repeated slot index",
                 100u, 100u + period, counter_frequency, 4u, 4u, period,
                 EVG_SCHEDULE_NON_MONOTONIC_SLOT, 0);
    check_jitter("backwards slot index",
                 100u, 100u + period, counter_frequency, 5u, 4u, period,
                 EVG_SCHEDULE_NON_MONOTONIC_SLOT, 0);
    check_jitter("zero period rejected",
                 100u, 200u, counter_frequency, 1u, 2u, 0u,
                 EVG_SCHEDULE_ZERO_PERIOD, 0);
    check_jitter("zero counter frequency rejected",
                 100u, 200u, 0u, 1u, 2u, period,
                 EVG_SCHEDULE_ZERO_COUNTER_FREQUENCY, 0);

    /* Large slot gaps and all relevant unsigned/signed arithmetic boundaries. */
    check_jitter("large valid slot difference",
                 0u, UINT64_MAX - 100u, counter_frequency,
                 0u, UINT64_MAX - 100u, 1u,
                 EVG_SCHEDULE_OK, 0);
    check_jitter("slot-period multiplication overflow",
                 0u, 1u, counter_frequency, 0u, UINT64_MAX, 2u,
                 EVG_SCHEDULE_ARITHMETIC_OVERFLOW, 0);
    check_jitter("counter-to-nanoseconds conversion overflow",
                 0u, UINT64_MAX, 1u, 0u, 1u, 1u,
                 EVG_SCHEDULE_ARITHMETIC_OVERFLOW, 0);
    check_jitter("positive signed jitter INT64_MAX boundary",
                 0u, (uint64_t)INT64_MAX + 1u, counter_frequency,
                 0u, 1u, 1u,
                 EVG_SCHEDULE_OK, INT64_MAX);
    check_jitter("positive signed jitter overflow",
                 0u, (uint64_t)INT64_MAX + 100u, counter_frequency,
                 0u, 1u, 1u,
                 EVG_SCHEDULE_JITTER_OUT_OF_RANGE, 0);
    check_jitter("negative signed jitter INT64_MIN boundary",
                 0u, 1u, counter_frequency,
                 0u, (uint64_t)INT64_MAX + 2u, 1u,
                 EVG_SCHEDULE_OK, INT64_MIN);
    check_jitter("negative signed jitter overflow",
                 0u, 1u, counter_frequency,
                 0u, (uint64_t)INT64_MAX + 3u, 1u,
                 EVG_SCHEDULE_JITTER_OUT_OF_RANGE, 0);

    check_status("jitter calculation rejects null output",
                 evg_calculate_interarrival_jitter_ns(1u, 2u, counter_frequency,
                                                      1u, 2u, period, 0),
                 EVG_SCHEDULE_INVALID_ARGUMENT);
    check_status("counter conversion rejects null output",
                 evg_counter_delta_to_ns(1u, counter_frequency, 0),
                 EVG_SCHEDULE_INVALID_ARGUMENT);
    check_status("counter conversion exact UINT64_MAX boundary",
                 evg_counter_delta_to_ns(UINT64_MAX, counter_frequency, &converted_ns),
                 EVG_SCHEDULE_OK);
    check_u64("counter conversion exact UINT64_MAX result", converted_ns, UINT64_MAX);
    check_status("counter conversion exact 0.5 ns rounds upward",
                 evg_counter_delta_to_ns(1u, UINT64_C(2000000000), &converted_ns),
                 EVG_SCHEDULE_OK);
    check_u64("counter conversion rounded result", converted_ns, 1u);

    printf("EVG schedule arithmetic: %u PASS, %u FAIL\n", g_pass, g_fail);
    return (g_fail == 0u) ? 0 : 1;
}
