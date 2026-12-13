#define _POSIX_C_SOURCE 200809L
#if defined(__QNXNTO__)
#define _QNX_SOURCE
#endif

#include "evg_journey.h"
#include "evg_energy.h"
#include "evg_allocation.h"
#include "evg_link.h"
#include "evg_plant_parameters.h"
#include "evg_model_config.h"
#include "evg_plant.h"
#include "evg_schedule.h"
#include "evg_guardian_time.h"
#include "evg_guardian.h"
#include "evg_dispatch.h"
#include "evg_runtime_timer.h"
#include <unistd.h>

#include <errno.h>
#include <math.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(__QNXNTO__)
#include <sys/neutrino.h>
#include <sys/syspage.h>
#endif

/*
 * EVG QNX RT Application v0.9.5-RC1-R (runtime candidate)
 *
 * QNX OS task:       100 Hz, absolute CLOCK_MONOTONIC release schedule
 * Plant integration: 10 x 1 ms native-C steps per OS release
 * Timer backends: POSIX default; optional native QNX and HRT
 * Modes: strict fail-stop (default) or diagnostic skip-stale-slots (no catch-up)
 *
 * Timing measurements are deliberately split:
 *   - CLOCK_MONOTONIC: absolute release deadline/lateness (OS timebase)
 *   - ClockCycles:     high-resolution elapsed time and wake-to-wake period
 *   - CLOCK_THREAD_CPUTIME_ID: time actually spent executing on the CPU
 *
 * On QNX x86_64, ClockCycles() reads the TSC. Its conversion frequency is
 * obtained from SYSPAGE_ENTRY(qtime)->cycles_per_sec. QNX notes that the
 * x86_64 frequency value may be approximate; report it with every run.
 */
#define EVG_RT_CYCLE_NS             UINT64_C(10000000)
#define EVG_PLANT_STEP_NS           UINT64_C(1000000)
#define EVG_SUBSTEPS_PER_CYCLE      10u
#define EVG_RT_DEFAULT_SECONDS      10u
#ifndef EVG_RT_MAX_SECONDS
#define EVG_RT_MAX_SECONDS          60u
#endif
#if EVG_RT_MAX_SECONDS != 60u && EVG_RT_MAX_SECONDS != 600u
#error "Only 60s release or 600s endurance capacity supported"
#endif
#define EVG_RT_MAX_CYCLES           (EVG_RT_MAX_SECONDS * 100u)
#define EVG_RT_MAX_RELEASE_SAMPLES  (EVG_RT_MAX_CYCLES + 1u)

typedef enum {
    EVG_MODE_STRICT = 0,
    EVG_MODE_DIAGNOSTIC = 1
} evg_run_mode_t;

static volatile sig_atomic_t g_stop_requested = 0;
static uint64_t g_guardian_late_wakes = 0u;
static uint64_t g_guardian_max_release_lateness_ns = 0u;
static uint64_t g_guardian_snapshot_failures = 0u;
static uint64_t g_guardian_batches=0u, g_guardian_late_inhibits=0u;
static uint64_t g_guardian_advice_fallbacks=0u, g_guardian_hard_inhibits=0u;
static uint64_t g_guardian_last_flags=0u;
static uint64_t g_auth_deadline=0u, g_auth_advice=0u, g_auth_stops=0u;
static uint64_t g_batch_elapsed_ns[EVG_RT_MAX_CYCLES];
static uint64_t g_batch_cpu_ns[EVG_RT_MAX_CYCLES];
static uint64_t g_batch_non_cpu_ns[EVG_RT_MAX_CYCLES];
static uint64_t g_release_late_ns[EVG_RT_MAX_RELEASE_SAMPLES];
static int64_t  g_interarrival_jitter_ns[EVG_RT_MAX_CYCLES];
static uint64_t g_interarrival_abs_jitter_ns[EVG_RT_MAX_CYCLES];

#ifdef EVG_FI
#error "Legacy FI trace runner not supported by v0.9.1; use allocation component and demo tests"
#endif

static void on_signal(int signo)
{
    (void)signo;
    g_stop_requested = 1;
}

static int timespec_to_ns(const struct timespec *ts, uint64_t *timestamp_ns)
{
    if (ts == NULL || timestamp_ns == NULL || ts->tv_sec < 0 || ts->tv_nsec < 0L) {
        return 0;
    }
    return evg_timespec_parts_to_ns((uint64_t)ts->tv_sec,
                                    (uint64_t)ts->tv_nsec, timestamp_ns);
}

static int cmp_u64(const void *a, const void *b)
{
    const uint64_t x = *(const uint64_t *)a;
    const uint64_t y = *(const uint64_t *)b;
    return (x > y) - (x < y);
}

static int cmp_i64(const void *a, const void *b)
{
    const int64_t x = *(const int64_t *)a;
    const int64_t y = *(const int64_t *)b;
    return (x > y) - (x < y);
}

static uint64_t percentile_u64(const uint64_t *v, size_t n, unsigned p_permille)
{
    size_t index;
    if (n == 0u) return 0u;
    index = ((size_t)p_permille * n + 999u) / 1000u;
    if (index == 0u) index = 1u;
    if (index > n) index = n;
    return v[index - 1u];
}


static uint64_t abs_i64_u64(int64_t x)
{
    return (x < 0) ? (uint64_t)(-(x + 1)) + 1u : (uint64_t)x;
}

static int parse_uint(const char *text, unsigned *out)
{
    char *end = NULL;
    unsigned long value;
    if (text == NULL || out == NULL || text[0] == '\0' || text[0] == '-') return 0;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > 1000000ul) return 0;
    *out = (unsigned)value;
    return 1;
}

static uint64_t read_cycle_counter(void)
{
#if defined(__QNXNTO__)
    return ClockCycles();
#else
    struct timespec ts;
    uint64_t timestamp_ns = 0u;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0 ||
        !timespec_to_ns(&ts, &timestamp_ns)) {
        return 0u;
    }
    return timestamp_ns;
#endif
}

static uint64_t read_cycle_frequency(void)
{
#if defined(__QNXNTO__)
    return (uint64_t)SYSPAGE_ENTRY(qtime)->cycles_per_sec;
#else
    /* Host-only fallback: CLOCK_MONOTONIC is already in nanoseconds. */
    return UINT64_C(1000000000);
#endif
}

static int get_thread_cpu_time_ns(uint64_t *out_ns)
{
    struct timespec ts;
    if (out_ns == NULL) return 0;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts) != 0 ||
        !timespec_to_ns(&ts, out_ns)) return 0;
    return 1;
}

static void print_usage(const char *program)
{
    printf("Usage: %s [--duration-sec 1..%u] [--scheduler rr|fifo] [--priority N] [--timer posix|qnx-native|qnx-hrt] [--timer-tolerance-ns 1..1000000] [--timing-log PATH] [--mode strict|diagnostic] [--allocation fixed|optimized|transition|live] [--jev-v2 --jev-host IPv4 --jev-port PORT --jev-session ID] [--drive 1..13 --uncertainty 0..5] [--batch-log PATH]\n",
           program, EVG_RT_MAX_SECONDS);
#ifdef EVG_FI
    printf("FI options: --scenario NAME --trace-prefix PATH --seed N\n");
#endif
    printf("Runs a 100 Hz OS cycle; each cycle performs 10 x 1 ms plant steps.\n");
    printf("Reports ClockCycles elapsed timing, thread CPU time, and inter-arrival jitter.\n");
    printf("strict: stop on first missed release; diagnostic: skip stale slots and continue without catch-up.\n");
}

static int configure_scheduler(int requested_policy, int priority)
{
    struct sched_param param;
    int current_policy = 0;
    int rc;

    rc = pthread_getschedparam(pthread_self(), &current_policy, &param);
    if (rc != 0) {
        fprintf(stderr, "pthread_getschedparam before policy change: %s (%d)\n", strerror(rc), rc);
        return 0;
    }
    if (priority >= 0) {
        int lo=sched_get_priority_min(requested_policy), hi=sched_get_priority_max(requested_policy);
        if(lo<0 || hi<0 || priority<lo || priority>hi) {fprintf(stderr,"Priority outside policy range.\n");return 0;}
        param.sched_priority=priority;
    }
    const int expected_priority=param.sched_priority;
    rc = pthread_setschedparam(pthread_self(), requested_policy, &param);
    if (rc != 0) {
        fprintf(stderr, "pthread_setschedparam: %s (%d); requested policy not applied\n", strerror(rc), rc);
        return 0;
    }
    rc = pthread_getschedparam(pthread_self(), &current_policy, &param);
    if (rc != 0 || current_policy != requested_policy || param.sched_priority != expected_priority) {
        fprintf(stderr, "Scheduler policy verification failed.\n");
        return 0;
    }
    return 1;
}

static void print_scheduler(void)
{
    int policy = 0;
    struct sched_param param;
    int rc = pthread_getschedparam(pthread_self(), &policy, &param);
    if (rc != 0) {
        fprintf(stderr, "pthread_getschedparam: %s (%d)\n", strerror(rc), rc);
        printf("Scheduler: unavailable\n");
        return;
    }
    printf("Scheduler: %s, priority: %d\n",
           (policy == SCHED_FIFO) ? "SCHED_FIFO" :
           (policy == SCHED_RR) ? "SCHED_RR" :
           (policy == SCHED_OTHER) ? "SCHED_OTHER" : "OTHER/PLATFORM",
           param.sched_priority);
}

static void print_statistics(size_t cycles,
                             size_t batch_timing_samples,
                             size_t scheduled_slots,
                             size_t release_samples,
                             size_t interval_samples,
                             unsigned requested_seconds,
                             evg_run_mode_t run_mode,
                             uint64_t wall_start_ns,
                             uint64_t wall_end_ns,
                             uint64_t missed_cycles,
                             uint64_t release_deadline_misses,
                             uint64_t cycle_overruns,
                             uint64_t invalid_interarrival_observations,
                             uint64_t invalid_batch_timing_observations,
                             uint64_t cycles_per_sec,
                             const evg_plant_t *plant)
{
    double sum_wall = 0.0, sum_cpu = 0.0, sum_non_cpu = 0.0, sum_late = 0.0;
    double sum_jitter = 0.0;
    uint64_t max_wall = 0u, max_cpu = 0u, max_non_cpu = 0u, max_late = 0u;
    uint64_t max_abs_jitter = 0u;
    int64_t min_jitter = 0, max_jitter = 0;
    size_t jitter_le_100us = 0u, jitter_100_500us = 0u;
    size_t jitter_500us_1ms = 0u, jitter_1_2ms = 0u;
    size_t jitter_2_5ms = 0u, jitter_gt_5ms = 0u;
    double wall_s, achieved_hz;
    double final_state[EVG_PLANT_STATE_COUNT];
    size_t i;

    if (release_samples > EVG_RT_MAX_RELEASE_SAMPLES || cycles > EVG_RT_MAX_CYCLES ||
        batch_timing_samples > cycles || scheduled_slots > EVG_RT_MAX_CYCLES ||
        interval_samples > EVG_RT_MAX_CYCLES) {
        printf("ERROR: invalid statistics sample count.\n");
        return;
    }

    for (i = 0u; i < batch_timing_samples; ++i) {
        sum_wall += (double)g_batch_elapsed_ns[i];
        sum_cpu += (double)g_batch_cpu_ns[i];
        sum_non_cpu += (double)g_batch_non_cpu_ns[i];
        if (g_batch_elapsed_ns[i] > max_wall) max_wall = g_batch_elapsed_ns[i];
        if (g_batch_cpu_ns[i] > max_cpu) max_cpu = g_batch_cpu_ns[i];
        if (g_batch_non_cpu_ns[i] > max_non_cpu) max_non_cpu = g_batch_non_cpu_ns[i];
    }
    for (i = 0u; i < release_samples; ++i) {
        sum_late += (double)g_release_late_ns[i];
        if (g_release_late_ns[i] > max_late) max_late = g_release_late_ns[i];
    }
    for (i = 0u; i < interval_samples; ++i) {
        const uint64_t magnitude = abs_i64_u64(g_interarrival_jitter_ns[i]);
        sum_jitter += (double)g_interarrival_jitter_ns[i];
        if (magnitude > max_abs_jitter) max_abs_jitter = magnitude;
        if (i == 0u || g_interarrival_jitter_ns[i] < min_jitter) min_jitter = g_interarrival_jitter_ns[i];
        if (i == 0u || g_interarrival_jitter_ns[i] > max_jitter) max_jitter = g_interarrival_jitter_ns[i];
        if (magnitude <= UINT64_C(100000)) ++jitter_le_100us;
        else if (magnitude <= UINT64_C(500000)) ++jitter_100_500us;
        else if (magnitude <= UINT64_C(1000000)) ++jitter_500us_1ms;
        else if (magnitude <= UINT64_C(2000000)) ++jitter_1_2ms;
        else if (magnitude <= UINT64_C(5000000)) ++jitter_2_5ms;
        else ++jitter_gt_5ms;
        g_interarrival_abs_jitter_ns[i] = magnitude;
    }

    wall_s = (double)(wall_end_ns - wall_start_ns) / 1.0e9;
    achieved_hz = (wall_s > 0.0) ? (double)cycles / wall_s : 0.0;

    if (batch_timing_samples > 0u) {
        qsort(g_batch_elapsed_ns, batch_timing_samples, sizeof(g_batch_elapsed_ns[0]), cmp_u64);
        qsort(g_batch_cpu_ns, batch_timing_samples, sizeof(g_batch_cpu_ns[0]), cmp_u64);
        qsort(g_batch_non_cpu_ns, batch_timing_samples, sizeof(g_batch_non_cpu_ns[0]), cmp_u64);
    }
    if (release_samples > 0u) qsort(g_release_late_ns, release_samples, sizeof(g_release_late_ns[0]), cmp_u64);
    if (interval_samples > 0u) {
        qsort(g_interarrival_jitter_ns, interval_samples, sizeof(g_interarrival_jitter_ns[0]), cmp_i64);
        qsort(g_interarrival_abs_jitter_ns, interval_samples, sizeof(g_interarrival_abs_jitter_ns[0]), cmp_u64);
    }

    printf("\n=== EVG QNX 100 Hz RUNTIME REPORT v0.9.5-RC1-R ===\n");
    printf("Requested duration          : %u s\n", requested_seconds);
    printf("Run mode                    : %s\n", (run_mode == EVG_MODE_DIAGNOSTIC) ? "DIAGNOSTIC (continue, skip stale slots)" : "STRICT (fail-stop)");
    printf("OS release period           : %.3f ms (%.1f Hz target)\n",
           (double)EVG_RT_CYCLE_NS / 1.0e6, 1.0e9 / (double)EVG_RT_CYCLE_NS);
    printf("Plant integration step      : %.3f ms; %u substeps/release\n",
           (double)EVG_PLANT_STEP_NS / 1.0e6, EVG_SUBSTEPS_PER_CYCLE);
    printf("Scheduled release slots     : %zu / %u\n", scheduled_slots, requested_seconds * 100u);
    printf("Completed OS cycles         : %zu\n", cycles);
    printf("Release observations        : %zu\n", release_samples);
    printf("Completed plant substeps    : %" PRIu64 "\n", plant->tick_index);
    printf("Simulated model time        : %.3f s\n",
           (double)plant->tick_index * (double)EVG_PLANT_STEP_NS / 1.0e9);
    printf("Wall-clock elapsed          : %.6f s\n", wall_s);
    printf("Achieved plant-batch rate   : %.3f Hz\n", achieved_hz);

    printf("\nGuardian v0.7.1 timebase and authority:\n");
    printf("  wake snapshots recorded    : %zu\n", release_samples - (size_t)g_guardian_snapshot_failures);
    printf("  snapshot construction fail : %" PRIu64 "\n", g_guardian_snapshot_failures);
    printf("  full-period-late wakes     : %" PRIu64 "\n", g_guardian_late_wakes);
    printf("  max wake lateness          : %.3f us\n", (double)g_guardian_max_release_lateness_ns / 1000.0);
    printf("  timebase separation        : freshness=CLOCK_MONOTONIC; simulation=executed plant steps\n");
    printf("  missed slot policy         : no simulation advance; next wake gets new snapshot\n");
    printf("  legacy cap age semantics   : local receipt timestamp only; live split checked separately using source and receipt age\n");
    printf("  guardian decisions         : %" PRIu64 "\n", g_guardian_batches);
    printf("  no legacy cap advice       : %" PRIu64 "\n", g_guardian_advice_fallbacks);
    printf("  late-wake torque inhibits  : %" PRIu64 "\n", g_guardian_late_inhibits);
    printf("  hard-input/plant inhibits  : %" PRIu64 "\n", g_guardian_hard_inhibits);
    printf("  dispatch deadline inhibits : %" PRIu64 "\n", g_auth_deadline);
    printf("  dispatch advice inhibits   : %" PRIu64 "\n", g_auth_advice);
    printf("  dispatch gate stops        : %" PRIu64 "\n", g_auth_stops);
    printf("  last guardian flags        : 0x%08" PRIx64 "\n", g_guardian_last_flags);
#ifdef EVG_FI
    printf("  guardian scope             : test-injected inputs; no external advisory receiver\n");
#else
    printf("  guardian scope             : deterministic allocator; optional live split advisory; no legacy cap receiver\n");
#endif
    printf("\nClockCycles timing (elapsed wall time; includes preemption):\n");
    printf("  counter frequency         : %" PRIu64 " cycles/s\n", cycles_per_sec);
    printf("  valid batch timing samples: %zu / %zu\n", batch_timing_samples, cycles);
    printf("  invalid batch timing obs. : %" PRIu64 "\n", invalid_batch_timing_observations);
    printf("  batch mean / max          : %.3f / %.3f us\n",
           (batch_timing_samples > 0u ? sum_wall / (double)batch_timing_samples : 0.0) / 1000.0,
           (double)max_wall / 1000.0);
    printf("  batch p99 / p99.9         : %.3f / %.3f us\n",
           (double)percentile_u64(g_batch_elapsed_ns, batch_timing_samples, 990u) / 1000.0,
           (double)percentile_u64(g_batch_elapsed_ns, batch_timing_samples, 999u) / 1000.0);

    printf("\nThread CPU time (time actually executing):\n");
    printf("  batch mean / max          : %.3f / %.3f us\n",
           (batch_timing_samples > 0u ? sum_cpu / (double)batch_timing_samples : 0.0) / 1000.0,
           (double)max_cpu / 1000.0);
    printf("  batch p99 / p99.9         : %.3f / %.3f us\n",
           (double)percentile_u64(g_batch_cpu_ns, batch_timing_samples, 990u) / 1000.0,
           (double)percentile_u64(g_batch_cpu_ns, batch_timing_samples, 999u) / 1000.0);
    printf("  elapsed-minus-CPU mean/max: %.3f / %.3f us (includes preemption + measurement overhead)\n",
           (batch_timing_samples > 0u ? sum_non_cpu / (double)batch_timing_samples : 0.0) / 1000.0,
           (double)max_non_cpu / 1000.0);

    printf("\nSlot-relative wake-to-wake inter-arrival jitter:\n");
    printf("  valid intervals measured  : %zu\n", interval_samples);
    printf("  invalid interval obs.     : %" PRIu64 "\n", invalid_interarrival_observations);
    printf("  expected interval         : slot-index difference x 10 ms\n");
    printf("  signed mean jitter        : %.3f us\n",
           interval_samples > 0u ? (sum_jitter / (double)interval_samples) / 1000.0 : 0.0);
    printf("  min / max signed jitter   : %.3f / %.3f us\n",
           (double)min_jitter / 1000.0, (double)max_jitter / 1000.0);
    printf("  max absolute jitter       : %.3f us\n", (double)max_abs_jitter / 1000.0);
    printf("  abs jitter p99 / p99.9    : %.3f / %.3f us\n",
           (double)percentile_u64(g_interarrival_abs_jitter_ns, interval_samples, 990u) / 1000.0,
           (double)percentile_u64(g_interarrival_abs_jitter_ns, interval_samples, 999u) / 1000.0);
    printf("  abs jitter histogram      : <=100us=%zu, 100-500us=%zu, 0.5-1ms=%zu, 1-2ms=%zu, 2-5ms=%zu, >5ms=%zu\n",
           jitter_le_100us, jitter_100_500us, jitter_500us_1ms, jitter_1_2ms, jitter_2_5ms, jitter_gt_5ms);

    printf("\nAbsolute release lateness vs CLOCK_MONOTONIC schedule:\n");
    printf("  mean / max                : %.3f / %.3f us\n",
           (release_samples > 0u ? sum_late / (double)release_samples : 0.0) / 1000.0,
           (double)max_late / 1000.0);
    printf("  p99 / p99.9               : %.3f / %.3f us\n",
           (double)percentile_u64(g_release_late_ns, release_samples, 990u) / 1000.0,
           (double)percentile_u64(g_release_late_ns, release_samples, 999u) / 1000.0);
    printf("  release deadline misses   : %" PRIu64 " (wake >= 10 ms late)\n", release_deadline_misses);
    printf("  missed release slots      : %" PRIu64 "\n", missed_cycles);
    printf("  batch execution overruns  : %" PRIu64 "\n", cycle_overruns);

    if (evg_plant_get_state(plant, final_state) == EVG_PLANT_OK) {
        printf("\nFinal plant state:\n");
        printf("  vx                       : %.6f m/s\n", final_state[EVG_X_VX]);
        printf("  vy                       : %.6f m/s\n", final_state[EVG_X_VY]);
        printf("  yaw rate                 : %.6f rad/s\n", final_state[EVG_X_YAW_RATE]);
        printf("  SOC                      : %.6f\n", final_state[EVG_X_SOC]);
        printf("  battery temperature      : %.6f degC\n", final_state[EVG_X_BATTERY_TEMP]);
    }
    printf("============================================\n");
}

int main(int argc, char **argv)
{
    if(setvbuf(stdout,NULL,_IOLBF,0)!=0)return EXIT_FAILURE;
    unsigned duration_sec = EVG_RT_DEFAULT_SECONDS,drive_id=0,uncertainty_id=0;
    evg_plant_t controller_view; double actual_a[2];
    int allocation_mode=0,jev_v2=0;
    const char *jev_host=NULL,*batch_log=NULL,*timing_log=NULL;
    evg_timer_t timer={EVG_TIMER_POSIX,UINT64_C(10000),0};
    int requested_priority=-1, tolerance_given=0;
    size_t timing_count=0;
    typedef struct {
        uint64_t slot,deadline,wake,decision,acquired,receipt,last_gate,last_committed,finish,cpu,elapsed,steps,skipped_after;
        int64_t jitter;
        unsigned wait_interrupts,early_wakes,wait_ok,jitter_valid,timing_valid,completed,gate_flags;
        int wait_error;
    } timing_row_t;
    static timing_row_t timing_rows[EVG_RT_MAX_CYCLES];
    unsigned jev_port=49092; uint64_t jev_session=0;
    evg_link_t link; evg_lease_t batch_lease;
    size_t trace_count=0;
    typedef struct {uint64_t slot,seq,source,acquired,receipt,decision,steps,advised_steps,expired_steps,last_dispatch; double demand,beta,front,rear,vx,pos,chemical,wheel,max_error; uint64_t horizon_reject,rejected_seq,rejected_source,rejected_acquired,rejected_receipt;} batch_row_t;
    static batch_row_t rows[EVG_RT_MAX_CYCLES];
    uint64_t alloc_fallback=0,alloc_bad_pref=0,alloc_shortfall=0,alloc_reduced=0;
    uint64_t horizon_rejects=0,lease_nonzero_attempts=0;
    double max_shortfall=0, max_authority_excess=0;
    evg_allocation_t allocation;
    evg_split_preference_t preference;
    double demand=0;
    evg_run_mode_t run_mode = EVG_MODE_STRICT;
    #if defined(__QNXNTO__)
    int requested_policy = SCHED_RR;
#else
    int requested_policy = SCHED_OTHER; /* host smoke-test default only */
#endif
    uint64_t requested_cycles, cycles_per_sec;
    int i, status;
    struct sigaction sa;
    struct timespec now_ts, resolution;
    uint64_t start_ns, next_release_ns, wall_start_ns, wall_end_ns, diagnostic_end_ns;
    uint64_t missed_cycles = 0u, release_deadline_misses = 0u, cycle_overruns = 0u;
    uint64_t invalid_interarrival_observations = 0u;
    uint64_t invalid_batch_timing_observations = 0u;
    uint64_t previous_release_cycles = 0u, previous_release_slot = 0u;
    int have_previous_release = 0;
    int runtime_error = 0;
    size_t cycles = 0u, batch_timing_samples = 0u;
    size_t scheduled_slots = 0u, release_samples = 0u, interval_samples = 0u;
    evg_plant_t plant;
    evg_energy_t energy={0};
    evg_plant_input_t input;
    evg_plant_output_t output={0};
    evg_guardian_t guardian;
    evg_guard_result_t guardian_result;
    evg_guardian_time_snapshot_t guardian_snapshot;

    for (i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--help") == 0) {
            print_usage(argv[0]);
            return EXIT_SUCCESS;
#ifdef EVG_FI
        } else if (strcmp(argv[i], "--scenario") == 0 && i+1 < argc) {
            fi_scenario=argv[++i]; if(!fi_known(fi_scenario)) return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--trace-prefix") == 0 && i+1 < argc) {
            fi_prefix=argv[++i]; if(strlen(fi_prefix)>950u) return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--seed") == 0 && i+1 < argc) {
            if(!parse_uint(argv[++i],&fi_seed)) return EXIT_FAILURE;
#endif
        } else if (strcmp(argv[i], "--drive") == 0 && i+1<argc) {
            if(!parse_uint(argv[++i],&drive_id)||drive_id<1||drive_id>EVG931_LAST)return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--uncertainty") == 0 && i+1<argc) {
            if(!parse_uint(argv[++i],&uncertainty_id)||uncertainty_id>EVG931_MAX_UNCERTAINTY)return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--allocation") == 0 && i+1 < argc) {
            const char *m=argv[++i];
            if(strcmp(m,"fixed")==0) allocation_mode=0;
            else if(strcmp(m,"optimized")==0) allocation_mode=1;
            else if(strcmp(m,"transition")==0) allocation_mode=2;
            else if(strcmp(m,"live")==0) allocation_mode=3;
            else return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--jev-v2") == 0) {
            jev_v2=1;
        } else if (strcmp(argv[i], "--jev-host") == 0 && i+1<argc) {
            jev_host=argv[++i];
        } else if (strcmp(argv[i], "--jev-port") == 0 && i+1<argc) {
            if(!parse_uint(argv[++i],&jev_port)||!jev_port||jev_port>65535)return EXIT_FAILURE;
        } else if (strcmp(argv[i], "--jev-session") == 0 && i+1<argc) {
            char *end; const char *v=argv[++i]; unsigned long long id;
            if(*v<'0'||*v>'9')return EXIT_FAILURE;
            errno=0;id=strtoull(v,&end,10);if(errno||*end||!id)return EXIT_FAILURE;jev_session=(uint64_t)id;
        } else if (strcmp(argv[i], "--timer") == 0 && i+1<argc) {
            if(!evg_timer_parse(argv[++i],&timer.mode)){fprintf(stderr,"Invalid timer backend.\n");return EXIT_FAILURE;}
        } else if (strcmp(argv[i], "--timer-tolerance-ns") == 0 && i+1<argc) {
            unsigned value; if(!parse_uint(argv[++i],&value)||!value){fprintf(stderr,"Invalid timer tolerance.\n");return EXIT_FAILURE;}
            timer.tolerance_ns=value;tolerance_given=1;
        } else if (strcmp(argv[i], "--priority") == 0 && i+1<argc) {
            unsigned value; if(!parse_uint(argv[++i],&value)){fprintf(stderr,"Invalid priority.\n");return EXIT_FAILURE;}
            requested_priority=(int)value;
        } else if (strcmp(argv[i], "--timing-log") == 0 && i+1<argc) {
            timing_log=argv[++i];
        } else if (strcmp(argv[i], "--batch-log") == 0 && i+1<argc) {
            batch_log=argv[++i];
        } else if (strcmp(argv[i], "--duration-sec") == 0 && i + 1 < argc) {
            if (!parse_uint(argv[++i], &duration_sec) || duration_sec < 1u || duration_sec > EVG_RT_MAX_SECONDS) {
                print_usage(argv[0]);
                return EXIT_FAILURE;
            }
        } else if (strcmp(argv[i], "--scheduler") == 0 && i + 1 < argc) {
            const char *policy_name = argv[++i];
            if (strcmp(policy_name, "rr") == 0) requested_policy = SCHED_RR;
            else if (strcmp(policy_name, "fifo") == 0) requested_policy = SCHED_FIFO;
            else {
                print_usage(argv[0]);
                return EXIT_FAILURE;
            }
        } else if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) {
            const char *mode_name = argv[++i];
            if (strcmp(mode_name, "strict") == 0) run_mode = EVG_MODE_STRICT;
            else if (strcmp(mode_name, "diagnostic") == 0) run_mode = EVG_MODE_DIAGNOSTIC;
            else {
                print_usage(argv[0]);
                return EXIT_FAILURE;
            }
        } else {
            print_usage(argv[0]);
            return EXIT_FAILURE;
        }
    }

    if(tolerance_given && timer.mode!=EVG_TIMER_HRT){fprintf(stderr,"Tolerance requires qnx-hrt.\n");return EXIT_FAILURE;}
    if(timing_log && (!*timing_log || (batch_log && !strcmp(timing_log,batch_log)))){fprintf(stderr,"Timing log must be distinct from batch log.\n");return EXIT_FAILURE;}
    if((!drive_id&&uncertainty_id)||(drive_id&&((allocation_mode==2||(allocation_mode==3&&!jev_v2))||(drive_id<=6&&(duration_sec>24||uncertainty_id>4))||(drive_id>=7&&duration_sec*100u>evg931_batches(drive_id))))){fprintf(stderr,"Dynamic drive requires fixed/optimized or live --jev-v2 and valid scenario duration/uncertainty.\n");return EXIT_FAILURE;}
    evg_link_init(&link,jev_session);
    if(jev_v2&&allocation_mode!=3){fprintf(stderr,"--jev-v2 requires live allocation\n");return EXIT_FAILURE;}
    if(allocation_mode==3 && (!jev_host||!jev_session)){fprintf(stderr,"Live mode requires --jev-host and a new nonzero --jev-session\n");return EXIT_FAILURE;}
    if(allocation_mode!=3 && (jev_host||jev_session)){fprintf(stderr,"JEV endpoint only valid in live mode\n");return EXIT_FAILURE;}
    if(batch_log)memset(rows,0,sizeof(rows));
    if(timing_log)memset(timing_rows,0,sizeof(timing_rows));
    requested_cycles = (uint64_t)duration_sec * 100u;
    if (requested_cycles > EVG_RT_MAX_CYCLES) return EXIT_FAILURE;

    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_signal;
    sigemptyset(&sa.sa_mask);
    if (sigaction(SIGINT, &sa, NULL) != 0 || sigaction(SIGTERM, &sa, NULL) != 0) {
        perror("sigaction");
        return EXIT_FAILURE;
    }

    status = drive_id?((drive_id<=6?evg93_initial(drive_id,&plant):evg931_initial(drive_id,&plant))?EVG_PLANT_OK:EVG_PLANT_INVALID_PARAMETERS):evg_plant_init_default(&plant);
    printf("Drive scenario %u; uncertainty %u (0 = original nominal)\n",drive_id,uncertainty_id);
    if (status != EVG_PLANT_OK) {
        fprintf(stderr, "EVG plant initialisation failed: status=%d\n", status);
        return EXIT_FAILURE;
    }

    /* Initial input storage; allocator provides total-demand commands. No external JEV receiver. */
    evg_guardian_init(&guardian,1u);
    input.front_motor_torque_request_nm = 50.0;
    input.rear_motor_torque_request_nm = 75.0;
    input.steering_angle_rad = 0.0;
    input.road_friction_coefficient = 0.95;
    input.road_grade_rad = 0.0;

#ifdef EVG_FI
    if(!fi_prefix) {fprintf(stderr,"FI requires --trace-prefix and optional --scenario NAME --seed N\n");return EXIT_FAILURE;}
    if(fi_is("low_speed"))plant.state[EVG_X_VX]=.5001;
    if(fi_is("overspeed"))plant.state[EVG_X_VX]=65.;
    if(fi_is("plant_soc_dis"))plant.state[EVG_X_SOC]=.105;
    if(fi_is("plant_soc_chg"))plant.state[EVG_X_SOC]=.949;
    if(fi_is("plant_temp_derate"))plant.state[EVG_X_BATTERY_TEMP]=59.;
    if(fi_is("plant_hot"))plant.state[EVG_X_BATTERY_TEMP]=60.;
    /* Touch bounded buffers before timing starts (not a memory-lock guarantee). */
    memset(fi_releases,0,sizeof(fi_releases)); memset(fi_steps,0,sizeof(fi_steps));
    printf("EVG v0.8.2 FAULT-INJECTION BUILD; scenario=%s seed=%u; not for vehicle actuation\n",fi_scenario,fi_seed);
#endif
    if(jev_v2)link.version=2;
    if(allocation_mode==3 && !evg_link_open(&link,jev_host,jev_port)){perror("JEV UDP setup");return EXIT_FAILURE;}
    if (!configure_scheduler(requested_policy,requested_priority)) return EXIT_FAILURE;
    print_scheduler();

    if (clock_getres(CLOCK_MONOTONIC, &resolution) != 0) {
        perror("clock_getres(CLOCK_MONOTONIC)");
        return EXIT_FAILURE;
    }
    printf("CLOCK_MONOTONIC reported resolution: %" PRIu64 " ns\n",
           (uint64_t)resolution.tv_sec * UINT64_C(1000000000) + (uint64_t)resolution.tv_nsec);

    printf("Runtime identity: uid=%lu euid=%lu gid=%lu egid=%lu\n",(unsigned long)getuid(),(unsigned long)geteuid(),(unsigned long)getgid(),(unsigned long)getegid());
    printf("Timer backend: %s\n",evg_timer_name(timer.mode));
#ifdef __QNXNTO__
    if(timer.mode==EVG_TIMER_HRT && (getuid()==0 || geteuid()==0)){fprintf(stderr,"HRT requires non-root execution; use scoped launch.\n");return EXIT_FAILURE;}
#endif
    {int rc=evg_timer_init(&timer,&evg_system_timer_ops);if(rc){fprintf(stderr,"Timer initialization failed (%s): %s (%d); no fallback.\n",evg_timer_name(timer.mode),strerror(rc),rc);return EXIT_FAILURE;}}
    if(timer.mode==EVG_TIMER_HRT)printf("HRT tolerance request accepted: %" PRIu64 " ns (previous=%" PRIu64 ")\n",timer.tolerance_ns,timer.previous_tolerance_ns);
    cycles_per_sec = read_cycle_frequency();
    if (cycles_per_sec == 0u) {
        fprintf(stderr, "ClockCycles frequency is zero; cannot report elapsed timings.\n");
        return EXIT_FAILURE;
    }
    printf("Elapsed-time counter: %s | frequency: %" PRIu64 " cycles/s\n",
#if defined(__QNXNTO__)
           "QNX ClockCycles/TSC",
#else
           "host CLOCK_MONOTONIC fallback",
#endif
           cycles_per_sec);
#if defined(__QNXNTO__)
    printf("NOTE: QNX documents x86_64 cycles_per_sec as an estimated value; use it for diagnostic timing, not a calibrated metrology claim.\n");
#endif
    printf("Parameter artifact SHA-256: %s\n", EVG_CONFIG_SHA256);
    printf("Plant API model: %s | API v%u\n", EVG_PLANT_MODEL_VERSION, EVG_PLANT_API_VERSION);
#ifdef EVG_RC1_WAKE_TEST
    printf("RC1 runtime variant: wake-test; capacity=%u s\n",EVG_RT_MAX_SECONDS);
#else
    printf("RC1 runtime variant: %s; capacity=%u s\n",EVG_RT_MAX_SECONDS==600u?"endurance":"release",EVG_RT_MAX_SECONDS);
#endif
    printf("Allocation scenario: %s; %s\n", allocation_mode==0?"fixed":allocation_mode==1?"optimized":allocation_mode==2?"transition":"live",allocation_mode==3?"UDP advisory, independent of control authority":"in-process baseline; NO live JEV");
    if(allocation_mode==3)printf("JEV peer %s:%u session=%" PRIu64 "\n",jev_host,jev_port,jev_session);
    printf("Starting %" PRIu64 " OS cycles; each cycle performs %u x 1 ms plant steps.\n",
           requested_cycles, EVG_SUBSTEPS_PER_CYCLE);
    printf("Requested scheduler policy: %s.\n",
           (requested_policy == SCHED_FIFO) ? "SCHED_FIFO" :
           (requested_policy == SCHED_RR) ? "SCHED_RR" : "SCHED_OTHER");
    printf("Run mode: %s.\n", (run_mode == EVG_MODE_DIAGNOSTIC) ?
           "DIAGNOSTIC (continue after late releases; skip stale slots, no catch-up)" :
           "STRICT (stop on first full-period late release or batch overrun)");
#ifdef EVG_FI
    printf("FI in-memory release/substep tracing; CSV export after observation window.\n");
#else
    printf("No file I/O in control loop; optional bounded batch trace exported after run.\n");
#endif
    fflush(stdout);

    if (clock_gettime(CLOCK_MONOTONIC, &now_ts) != 0) {
        perror("clock_gettime start");
        return EXIT_FAILURE;
    }
    if (!timespec_to_ns(&now_ts, &start_ns)) {
        fprintf(stderr, "CLOCK_MONOTONIC start timestamp is invalid or out of range.\n");
        return EXIT_FAILURE;
    }
    wall_start_ns = start_ns;
    if (!evg_advance_release_deadline(start_ns, 1u, EVG_RT_CYCLE_NS, &next_release_ns) ||
        !evg_advance_release_deadline(start_ns, requested_cycles, EVG_RT_CYCLE_NS,
                                      &diagnostic_end_ns)) {
        fprintf(stderr, "Initial absolute schedule deadline arithmetic overflow.\n");
        return EXIT_FAILURE;
    }

    while (scheduled_slots < (size_t)requested_cycles && !g_stop_requested) {
        uint64_t release_cycles, actual_release_ns, batch_start_cycles, batch_end_cycles;
        uint64_t cpu_start_ns, cpu_end_ns, batch_cpu_ns, batch_elapsed_ns;
        uint64_t batch_start_monotonic_ns;
        uint64_t current_release_slot = (uint64_t)scheduled_slots + 1u;
        unsigned substep;
        double prior_f=guardian.previous_front_nm, prior_r=guardian.previous_rear_nm;
        uint64_t advice_receipt=0u, last_check;

        timing_row_t *tr=NULL;
        evg_timer_observation_t observation;
        if(timing_log){
            if(timing_count>=EVG_RT_MAX_CYCLES){fprintf(stderr,"Timing trace full.\n");runtime_error=1;break;}
            tr=&timing_rows[timing_count++];tr->slot=current_release_slot;tr->deadline=next_release_ns;
        }
        int wait_rc=evg_timer_wait(&timer,&evg_system_timer_ops,next_release_ns,&g_stop_requested,&observation);
#ifdef EVG_RC1_WAKE_TEST
        /* Isolated test binary only: induce real lateness. */
        if(wait_rc==0 && current_release_slot==101u){
            struct timespec delay={0,20000000L}, observed;
            while(nanosleep(&delay,&delay)!=0){if(errno!=EINTR)return EXIT_FAILURE;}
            if(clock_gettime(CLOCK_MONOTONIC,&observed)!=0||
               !timespec_to_ns(&observed,&observation.wake_ns))return EXIT_FAILURE;
            fprintf(stderr,"RC1_TEST_WAKE_INJECTION slot=101\n");
        }
#endif
        release_cycles=read_cycle_counter();
        if(tr){tr->wake=observation.wake_ns;tr->wait_interrupts=observation.interrupts;tr->early_wakes=observation.early_wakes;tr->wait_error=wait_rc;tr->wait_ok=wait_rc==0;}
        if(wait_rc){if(wait_rc!=ECANCELED || !g_stop_requested){fprintf(stderr,"Timer wait failed: %s (%d)\n",strerror(wait_rc),wait_rc);runtime_error=1;}break;}
        if(g_stop_requested)break;
        actual_release_ns=observation.wake_ns;
        if(actual_release_ns<next_release_ns){fprintf(stderr,"Early release rejected.\n");runtime_error=1;break;}

        if (release_samples >= EVG_RT_MAX_RELEASE_SAMPLES) {
            fprintf(stderr, "Release sample buffer exhausted.\n");
            runtime_error = 1;
            break;
        }
        g_release_late_ns[release_samples] = (actual_release_ns > next_release_ns)
            ? actual_release_ns - next_release_ns : 0u;
        ++release_samples;
#ifdef EVG_FI
        fi_begin(current_release_slot,cycles,missed_cycles,next_release_ns,actual_release_ns,plant.tick_index);
#endif

        /* Derive a wake snapshot; FI may deliberately corrupt its copy.
         * The completed batch count excludes this not-yet-executed batch.
         */
        {
            if (!evg_guardian_make_time_snapshot(current_release_slot,
                    (uint64_t)cycles, missed_cycles, actual_release_ns,
                    next_release_ns, EVG_RT_CYCLE_NS, &guardian_snapshot)) {
                ++g_guardian_snapshot_failures;
                fprintf(stderr, "Guardian time snapshot invalid at release slot %" PRIu64 "\n",
                        current_release_slot);
                runtime_error = 1;
                break;
            }
#ifdef EVG_FI
            fi_row->t=guardian_snapshot;
#endif
            if (guardian_snapshot.full_period_late) ++g_guardian_late_wakes;
            if (guardian_snapshot.release_lateness_ns > g_guardian_max_release_lateness_ns)
                g_guardian_max_release_lateness_ns = guardian_snapshot.release_lateness_ns;
        }

        if (have_previous_release) {
            int64_t jitter_ns = 0;
            const evg_schedule_status_t jitter_status = evg_calculate_interarrival_jitter_ns(
                previous_release_cycles, release_cycles, cycles_per_sec,
                previous_release_slot, current_release_slot, EVG_RT_CYCLE_NS,
                &jitter_ns);
            if (jitter_status == EVG_SCHEDULE_OK) {
                if (interval_samples < EVG_RT_MAX_CYCLES) {
                    if(tr){tr->jitter=jitter_ns;tr->jitter_valid=1;}
                    g_interarrival_jitter_ns[interval_samples] = jitter_ns;
                    ++interval_samples;
                } else {
                    fprintf(stderr, "Inter-arrival sample buffer exhausted.\n");
                    runtime_error = 1;
                    break;
                }
            } else {
                ++invalid_interarrival_observations;
            }
        }
        /* Rebase after an invalid pair. The rejected interval is not included;
         * the next observation is compared with this latest counter/slot pair. */
        previous_release_cycles = release_cycles;
        previous_release_slot = current_release_slot;
        have_previous_release = 1;

        /* A full-period-late wake is a deadline miss in both modes.
         * Strict mode stops. Diagnostic mode executes at most this one batch,
         * then skips any subsequent absolute release slots already in the past.
         */
        if (g_release_late_ns[release_samples - 1u] >= EVG_RT_CYCLE_NS) {
            release_deadline_misses++;
            if (run_mode == EVG_MODE_STRICT) {
                missed_cycles = g_release_late_ns[release_samples - 1u] / EVG_RT_CYCLE_NS;
#ifdef EVG_FI
                fi_row->strict_stop=1;
#endif
                fprintf(stderr,
                        "Release was %.3f ms late (>= one full cycle); stopping without catch-up.\n",
                        (double)g_release_late_ns[release_samples - 1u] / 1.0e6);
                break;
            }
        }

        batch_start_cycles = read_cycle_counter();
        if (!get_thread_cpu_time_ns(&cpu_start_ns)) {
            fprintf(stderr, "CLOCK_THREAD_CPUTIME_ID start observation is unavailable or invalid.\n");
            runtime_error = 1;
            break;
        }
        if (clock_gettime(CLOCK_MONOTONIC, &now_ts) != 0) {
            perror("clock_gettime batch start");
            runtime_error = 1;
            break;
        }
        if (!timespec_to_ns(&now_ts, &batch_start_monotonic_ns)) {
            fprintf(stderr, "CLOCK_MONOTONIC batch-start timestamp is invalid or out of range.\n");
            runtime_error = 1;
            break;
        }

        /* Single authoritative torque approval before any plant substep.
         * NULL advisory is the explicit no-JEV baseline. No blocking or I/O.
         * Late wake forces zero request for the batch; missed slots are not
         * simulated and never grant additional slew allowance.
         */
#ifdef EVG_FI
        fi_row->start=batch_start_monotonic_ns;
        fi_inputs(cycles,&plant,&input,&guardian_snapshot,&guardian);
        if(fi_work_delay(cycles)){fi_row->delay=2;fi_row->injected=1;fi_delay();}
        fi_row->decision=fi_now();
        g_guardian_last_flags = evg_guardian_step(&guardian,&guardian_snapshot,
            fi_row->rf,fi_row->rr,fi_row->soc,fi_row->temp,
            fi_row->a.present?&fi_row->a:NULL,&guardian_result);
        fi_row->called=1; fi_row->g=guardian_result;
        advice_receipt=fi_row->a.receipt_monotonic_ns;
#else
        evg_allocation_demo((unsigned)cycles,allocation_mode==3?0:allocation_mode,&demand,&preference);
        if(drive_id>=7){evg931_drive_t drive;
            if(!evg931_drive(drive_id,(unsigned)cycles,&plant,&drive)||!evg931_truth(drive_id,uncertainty_id,(unsigned)cycles,actual_a)){runtime_error=1;goto runtime_done;}
            demand=drive.demand;input.road_friction_coefficient=drive.mu;input.road_grade_rad=drive.grade;
        }else if(drive_id){evg93_drive_t drive;
            if(!evg93_drive(drive_id,(unsigned)cycles,&drive)||!evg93_truth(uncertainty_id,(unsigned)cycles,actual_a)){runtime_error=1;goto runtime_done;}
            demand=drive.demand;input.road_friction_coefficient=drive.mu;input.road_grade_rad=drive.grade;
        }
        if(!evg93_controller_view(&plant,uncertainty_id!=0,&controller_view)){runtime_error=1;goto runtime_done;}
        memset(&batch_lease,0,sizeof(batch_lease));
        uint64_t decision_ns=guardian_snapshot.wake_monotonic_ns;
        int batch_selection=EVG_LINK_ABSENT;
        if(allocation_mode==3){
            struct timespec ts;
            if(!clock_gettime(CLOCK_MONOTONIC,&ts)&&timespec_to_ns(&ts,&decision_ns)&&decision_ns>=guardian_snapshot.wake_monotonic_ns){
                /* Publish once every five executed batches. ID is absolute release slot.
                 * Snapshot and acquisition stamp precede send; only successful sends enter ring. */
                if(cycles%5u==0u){
                    const double *v=plant.parameter;double vx=plant.state[EVG_X_VX];
                    evg_observation_t o={jev_session,current_release_slot,decision_ns,{demand,vx,vx/v[P_RW]*v[P_IF],vx/v[P_RW]*v[P_IR],plant.state[EVG_X_SOC],plant.state[EVG_X_BATTERY_TEMP],input.road_friction_coefficient,input.road_grade_rad,prior_f,prior_r},0};
                    if(jev_v2){evg_measurement_t m;evg_battery_envelope_t env;if(!evg93_envelope(&plant,&env)||!evg_measurement_snapshot(&plant,&output,plant.tick_index!=0,&env,&m)){runtime_error=1;goto runtime_done;}evg_link_send_v2(&link,&o,&m);}else evg_link_send(&link,&o);
                }
                evg_link_poll(&link);
                if(clock_gettime(CLOCK_MONOTONIC,&ts)||!timespec_to_ns(&ts,&decision_ns)||decision_ns<guardian_snapshot.wake_monotonic_ns){runtime_error=1;goto runtime_done;}
                batch_selection=evg_link_batch_preference(&link,decision_ns,demand,
                    next_release_ns,EVG_RT_CYCLE_NS,&preference,&batch_lease);
                if(batch_selection==EVG_LINK_SELECTED)++link.valid_batches;
                else if(batch_selection==EVG_LINK_HORIZON_REJECT)++horizon_rejects;
            }else{runtime_error=1;goto runtime_done;}
        }
        if(tr){tr->decision=decision_ns;tr->acquired=batch_lease.acquired;tr->receipt=batch_lease.receipt;}
        if(batch_log){batch_row_t *row=&rows[trace_count++];row->slot=current_release_slot;row->seq=batch_lease.seq;row->source=batch_lease.source;row->acquired=batch_lease.acquired;row->receipt=batch_lease.receipt;row->decision=decision_ns;row->demand=demand;row->beta=preference.status==EVG_PREF_VALID&&isfinite(preference.beta)?preference.beta:.5;
            if(batch_selection==EVG_LINK_HORIZON_REJECT){row->horizon_reject=1;row->rejected_seq=link.lease.seq;row->rejected_source=link.lease.source;row->rejected_acquired=link.lease.acquired;row->rejected_receipt=link.lease.receipt;}}
        status=evg_allocate_guarded(&controller_view,&guardian,&guardian_snapshot,demand,input.road_friction_coefficient,input.road_grade_rad,&preference,&allocation,&guardian_result);
        if(status!=EVG_ALLOC_OK){fprintf(stderr,"Allocation rejected at batch %zu status=%d\n",cycles,status);runtime_error=1;goto runtime_done;}
        g_guardian_last_flags=guardian_result.flags;
        if(allocation.flags&EVG_ALLOC_FALLBACK)++alloc_fallback;
        if(allocation.flags&EVG_ALLOC_BAD_PREF)++alloc_bad_pref;
#endif
        /* Guardian step updates ordering state but candidate torque is not yet dispatched. */
        guardian.previous_front_nm=prior_f; guardian.previous_rear_nm=prior_r;
#ifdef EVG_FI
        fi_row->history_f=prior_f;fi_row->history_r=prior_r;
#endif
        last_check=decision_ns;
        ++g_guardian_batches;
        if (g_guardian_last_flags & EVG_GUARD_LATE_WAKE) ++g_guardian_late_inhibits;
        if (g_guardian_last_flags & EVG_GUARD_NO_ADVICE) ++g_guardian_advice_fallbacks;
        if (g_guardian_last_flags & (EVG_GUARD_BAD_BASE|EVG_GUARD_BAD_TIME|EVG_GUARD_PLANT_INHIBIT))
            ++g_guardian_hard_inhibits;
        if (g_guardian_last_flags & (EVG_GUARD_BAD_BASE|EVG_GUARD_BAD_TIME)) {
            fprintf(stderr, "Guardian mandatory input invalid at slot %" PRIu64 "\n", current_release_slot);
            runtime_error=1;
            break;
        }

#ifdef EVG_FI
        if(fi_dispatch_delay(cycles)){fi_row->delay=3;fi_row->injected=1;fi_delay();}
#endif
        for (substep = 0u; substep < EVG_SUBSTEPS_PER_CYCLE; ++substep) {
            struct timespec dispatch_ts;
            uint64_t dispatch_ns=0u;
            int clock_ok;
            evg_dispatch_result_t auth;
#ifdef EVG_FI
            fi_step_t *trace=fi_prepare_step(&plant,&input,substep);
            if(!trace){runtime_error=1;goto runtime_done;}
            if(fi_mid_delay(cycles,substep)){fi_row->delay=4;fi_row->injected=1;fi_delay();}
            if(fi_mid_advice(cycles,substep)){fi_row->delay=5;fi_row->injected=1;fi_short_delay();}
#endif
            /* Check current-state feasibility before sampling dispatch time. Never
             * increase a command between releases; reductions persist in batch. */
            double checked_wheel=0, before_f=guardian_result.front_nm, before_r=guardian_result.rear_nm;
            if(!evg93_controller_view(&plant,uncertainty_id!=0,&controller_view)){runtime_error=1;goto runtime_done;}
            status=evg_allocation_finalize(&controller_view,demand,input.road_friction_coefficient,input.road_grade_rad,prior_f,prior_r,&guardian_result.front_nm,&guardian_result.rear_nm,&checked_wheel);
            if(status!=EVG_ALLOC_OK){fprintf(stderr,"Final allocation rejected at batch %zu substep %u status=%d\n",cycles,substep,status);runtime_error=1;goto runtime_done;}
            if(guardian_result.front_nm!=before_f||guardian_result.rear_nm!=before_r)++alloc_reduced;
            if(uncertainty_id&&!evg93_robust_point(&plant,guardian_result.front_nm,guardian_result.rear_nm)){runtime_error=1;goto runtime_done;}
            clock_ok=clock_gettime(CLOCK_MONOTONIC,&dispatch_ts)==0 && timespec_to_ns(&dispatch_ts,&dispatch_ns);
#ifdef EVG_FI
            if(fi_is("dispatch_clock_fail") && cycles==FI_TRIGGER && substep==5u){clock_ok=0;dispatch_ns=0u;fi_row->injected=1;}
#endif
            auth=evg_dispatch_check(&guardian_result,&guardian_snapshot,advice_receipt,EVG_RT_CYCLE_NS,last_check,clock_ok,dispatch_ns,run_mode==EVG_MODE_STRICT);
            /* Independent live lease gate. Expiry never extends from a duplicate or
             * a subsequent observation; held lease is immutable for this batch. */
            int expired=allocation_mode==3&&evg_link_gate(&batch_lease,clock_ok,dispatch_ns,demand,&auth);
            if(tr){tr->last_gate=dispatch_ns;tr->gate_flags|=auth.flags;}
            if(expired)++link.expired_steps;
            if(expired && (auth.front_nm!=0.0 || auth.rear_nm!=0.0)){
                ++lease_nonzero_attempts;runtime_error=1;
                fprintf(stderr,"Lease gate returned nonzero command; no plant call.\n");goto runtime_done;
            }
            if(auth.flags&EVG_AUTH_DEADLINE)++g_auth_deadline;
            if(auth.flags&EVG_AUTH_ADVICE)++g_auth_advice;
            if(auth.stop){
                ++g_auth_stops;
#ifdef EVG_FI
                fi_row->gate_stop_ns=dispatch_ns;fi_row->gate_stop_flags=auth.flags;
#endif
                if(auth.flags&(EVG_AUTH_CLOCK|EVG_AUTH_INVALID)){
                    fprintf(stderr,"Dispatch gate invalid clock or authorization; no plant call.\n");runtime_error=1;goto runtime_done;
                }
                /* Strict stop BEFORE the expired substep. Keep committed prefix,
                 * count missed future release slots, do not count a partial batch. */
                missed_cycles=(dispatch_ns-next_release_ns)/EVG_RT_CYCLE_NS;
                if(batch_start_monotonic_ns-next_release_ns<EVG_RT_CYCLE_NS)++cycle_overruns;
#ifdef EVG_FI
                fi_row->strict_stop=3;fi_row->finish=dispatch_ns;
#endif
                fprintf(stderr,"Dispatch deadline expired; strict stop before plant call.\n");goto runtime_done;
            }
            last_check=dispatch_ns;
            input.front_motor_torque_request_nm=auth.front_nm;
            input.rear_motor_torque_request_nm=auth.rear_nm;
            /* History tracks command actually invoked, not the candidate, nor
             * the physically limited motor torque. Rejected plant step is terminal. */
            guardian.previous_front_nm=input.front_motor_torque_request_nm;
            guardian.previous_rear_nm=input.rear_motor_torque_request_nm;
#ifdef EVG_FI
            /* Independent observation after gate, immediately before actual call.
             * If preempted in this gap, the oracle can expose (not hide) it. */
            uint64_t observed_dispatch_ns=fi_now();
#endif
            status=evg_energy_step_actual(&plant,&input,&output,&energy,drive_id?actual_a:NULL);
#ifdef EVG_FI
            fi_finish_step(trace,&plant,&input,&output,status,dispatch_ns,observed_dispatch_ns,auth.flags);
            fi_row->history_f=guardian.previous_front_nm;fi_row->history_r=guardian.previous_rear_nm;
#endif
            if (status != EVG_PLANT_OK) {
                fprintf(stderr, "Plant step failed at cycle %zu substep %u: status=%d\n", cycles, substep, status);
                runtime_error = 1;
                goto runtime_done;
            }
            if(tr){++tr->steps;tr->last_committed=dispatch_ns;}
            {double actual=(output.diagnostic[EVG_D_FX_FRONT]+output.diagnostic[EVG_D_FX_REAR])*plant.parameter[P_RW];
             double error=fabs(demand-actual),excess=fmax(0,fabs(actual)-fabs(demand));
             if(error>1e-8)++alloc_shortfall;
             max_shortfall=fmax(max_shortfall,error);max_authority_excess=fmax(max_authority_excess,excess);
             if(batch_log){batch_row_t *row=&rows[trace_count-1];++row->steps;row->last_dispatch=dispatch_ns;row->front=input.front_motor_torque_request_nm;row->rear=input.rear_motor_torque_request_nm;row->vx=plant.state[EVG_X_VX];row->pos=plant.state[EVG_X_POS_X];row->chemical=energy.chemical_j;row->wheel=energy.wheel_j;row->max_error=fmax(row->max_error,error);if(expired)++row->expired_steps;else if(batch_lease.seq&&!auth.flags&&!(guardian_result.flags&(EVG_GUARD_PLANT_INHIBIT|EVG_GUARD_LATE_WAKE)))++row->advised_steps;}
             if(excess>1e-8||(demand>0&&actual< -1e-8)||(demand<0&&actual>1e-8)){fprintf(stderr,"Committed authority discrepancy\n");runtime_error=1;goto runtime_done;}}

        }

        {
            const int cpu_end_valid = get_thread_cpu_time_ns(&cpu_end_ns);
            if (!cpu_end_valid) {
                fprintf(stderr, "CLOCK_THREAD_CPUTIME_ID end observation is unavailable or invalid.\n");
            }
            batch_end_cycles = read_cycle_counter();
            if (cpu_end_valid && batch_end_cycles > batch_start_cycles &&
                cpu_end_ns >= cpu_start_ns &&
                evg_counter_delta_to_ns(batch_end_cycles - batch_start_cycles,
                                        cycles_per_sec, &batch_elapsed_ns) == EVG_SCHEDULE_OK) {
                batch_cpu_ns = cpu_end_ns - cpu_start_ns;
                g_batch_elapsed_ns[batch_timing_samples] = batch_elapsed_ns;
                g_batch_cpu_ns[batch_timing_samples] = batch_cpu_ns;
                g_batch_non_cpu_ns[batch_timing_samples] = (batch_elapsed_ns > batch_cpu_ns)
                    ? batch_elapsed_ns - batch_cpu_ns : 0u;
                if(tr){tr->cpu=batch_cpu_ns;tr->elapsed=batch_elapsed_ns;tr->timing_valid=1;}
                ++batch_timing_samples;
            } else {
                /* The plant batch has completed even when a timing read fails.
                 * Count the batch below; exclude only its invalid timing sample. */
                ++invalid_batch_timing_observations;
            }
        }
        ++cycles;
        ++scheduled_slots;
        if(tr)tr->completed=1;
#ifdef EVG_FI
        fi_row->completed=1;
#endif

        /* Preserve the absolute schedule. If this batch reaches/passes a future
         * release, strict mode stops; diagnostic mode counts and skips every
         * stale slot, then waits for the next future absolute release. It never
         * runs back-to-back catch-up batches. */
        {
            uint64_t advanced_deadline_ns;
            if (!evg_advance_release_deadline(next_release_ns, 1u, EVG_RT_CYCLE_NS,
                                              &advanced_deadline_ns)) {
                fprintf(stderr, "Absolute release deadline overflow after completed batch.\n");
                runtime_error = 1;
                break;
            }
            next_release_ns = advanced_deadline_ns;
        }
        if (clock_gettime(CLOCK_MONOTONIC, &now_ts) != 0) {
            perror("clock_gettime batch finish");
            runtime_error = 1;
            break;
        }
        {
            uint64_t now_ns;
            if (!timespec_to_ns(&now_ts, &now_ns)) {
                fprintf(stderr, "CLOCK_MONOTONIC batch-finish timestamp is invalid or out of range.\n");
                runtime_error = 1;
                break;
            }
#ifdef EVG_FI
            fi_row->finish=now_ns;
#endif
            if(tr)tr->finish=now_ns;
            if (now_ns >= next_release_ns) {
                uint64_t slots_to_skip = evg_count_stale_release_slots(
                    now_ns, next_release_ns, EVG_RT_CYCLE_NS);
                /* Count a batch execution overrun only when the batch actually
                 * started before its next release deadline. If diagnostic mode
                 * began this batch after that deadline due to a late wake, record
                 * the release miss and skipped slot instead of blaming computation. */
                if (batch_start_monotonic_ns < next_release_ns) {
                    cycle_overruns++;
                }
                if (run_mode == EVG_MODE_STRICT) {
                    missed_cycles = slots_to_skip;
#ifdef EVG_FI
                    fi_row->strict_stop=2;
#endif
                    fprintf(stderr, "10 ms cycle deadline reached; stopping without catch-up (%" PRIu64 " release slot(s) missed).\n", missed_cycles);
                    break;
                }
                {
                    const size_t remaining_slots = (size_t)requested_cycles - scheduled_slots;
                    const uint64_t accounted_skip = (slots_to_skip > (uint64_t)remaining_slots)
                        ? (uint64_t)remaining_slots : slots_to_skip;
                    missed_cycles += accounted_skip;
                    if(tr)tr->skipped_after=accounted_skip;
#ifdef EVG_FI
                    fi_row->skipped_after=missed_cycles;
#endif
                    scheduled_slots += (size_t)accounted_skip;
                }
                {
                    uint64_t advanced_deadline_ns;
                    if (!evg_advance_release_deadline(next_release_ns, slots_to_skip,
                                                      EVG_RT_CYCLE_NS,
                                                      &advanced_deadline_ns)) {
                        fprintf(stderr, "Absolute release deadline overflow while skipping stale slots.\n");
                        runtime_error = 1;
                        break;
                    }
                    next_release_ns = advanced_deadline_ns;
                }
            }
        }
    }

runtime_done:
    /* In diagnostic mode, make the observation window a fixed wall-clock
     * duration even when the final scheduled slots were skipped. */
    if (run_mode == EVG_MODE_DIAGNOSTIC &&
        scheduled_slots >= (size_t)requested_cycles && !g_stop_requested) {
        evg_timer_observation_t tail;
        int rc=evg_timer_wait(&timer,&evg_system_timer_ops,diagnostic_end_ns,&g_stop_requested,&tail);
        if(rc && (rc!=ECANCELED || !g_stop_requested)){fprintf(stderr,"Final timer wait failed: %s\n",strerror(rc));runtime_error=1;}
    }
    if (clock_gettime(CLOCK_MONOTONIC, &now_ts) != 0) {
        perror("clock_gettime end");
        return EXIT_FAILURE;
    }
    if (!timespec_to_ns(&now_ts, &wall_end_ns) || wall_end_ns < wall_start_ns) {
        fprintf(stderr, "CLOCK_MONOTONIC end timestamp is invalid, non-monotonic or out of range.\n");
        return EXIT_FAILURE;
    }
    print_statistics(cycles, batch_timing_samples, scheduled_slots, release_samples,
                     interval_samples, duration_sec, run_mode, wall_start_ns, wall_end_ns,
                     missed_cycles, release_deadline_misses, cycle_overruns,
                     invalid_interarrival_observations, invalid_batch_timing_observations,
                     cycles_per_sec, &plant);

#ifdef EVG_FI
    if(!fi_export(runtime_error,g_stop_requested,cycles,scheduled_slots,missed_cycles,release_deadline_misses,cycle_overruns,plant.tick_index,(unsigned)requested_cycles,(int)run_mode)) {fprintf(stderr,"FI export failed\n");return EXIT_FAILURE;}
#endif
    printf("Allocation summary: mode=%d fallback_batches=%" PRIu64 " invalid_preference_batches=%" PRIu64 " shortfall_steps=%" PRIu64 " reduced_substeps=%" PRIu64 " max_shortfall_nm=%.12g max_authority_excess_nm=%.12g\n",allocation_mode,alloc_fallback,alloc_bad_pref,alloc_shortfall,alloc_reduced,max_shortfall,max_authority_excess);
    printf("Energy steps=%" PRIu64 " net_Wh=%.12g discharge_Wh=%.12g recovered_Wh=%.12g terminal_Wh=%.12g motor_loss_Wh=%.12g gear_loss_Wh=%.12g battery_loss_Wh=%.12g wheel_Wh=%.12g aux_Wh=%.12g\n",energy.steps,energy.chemical_j/3600,energy.discharge_j/3600,energy.recovered_j/3600,energy.terminal_j/3600,energy.motor_loss_j/3600,energy.gear_loss_j/3600,energy.battery_loss_j/3600,energy.wheel_j/3600,energy.aux_j/3600);
    if(allocation_mode==3){
        printf("JEV summary: sent=%" PRIu64 " send_failed=%" PRIu64 " received=%" PRIu64 " accepted=%" PRIu64 " rejected=%" PRIu64 " rx_errors=%" PRIu64 " budget_hits=%" PRIu64 " valid_batches=%" PRIu64 " expired_steps=%" PRIu64 "\n",link.sent,link.send_failed,link.received,link.accepted,link.rejected,link.rx_errors,link.budget_hits,link.valid_batches,link.expired_steps);
        evg_link_close(&link);
    }
    printf("RC1 lease summary: horizon_rejects=%" PRIu64 " lease_gate_inhibits=%" PRIu64 " lease_nonzero_attempts=%" PRIu64 "\n",
           horizon_rejects,link.expired_steps,lease_nonzero_attempts);
    if(batch_log){FILE *f=fopen(batch_log,"w");size_t j;if(!f){perror("batch log");return EXIT_FAILURE;}
        fprintf(f,"slot,seq,source,acquired_ns,receipt_ns,decision_ns,steps,advised_steps,expired_steps,last_dispatch_ns,demand_nm,beta,front_nm,rear_nm,vx_mps,pos_m,chemical_j,wheel_j,max_error_nm,horizon_reject,rejected_seq,rejected_source,rejected_acquired_ns,rejected_receipt_ns\n");
        for(j=0;j<trace_count;j++){batch_row_t *a=&rows[j];fprintf(f,"%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",a->slot,a->seq,a->source,a->acquired,a->receipt,a->decision,a->steps,a->advised_steps,a->expired_steps,a->last_dispatch,a->demand,a->beta,a->front,a->rear,a->vx,a->pos,a->chemical,a->wheel,a->max_error,a->horizon_reject,a->rejected_seq,a->rejected_source,a->rejected_acquired,a->rejected_receipt);}
        if(ferror(f)){fclose(f);return EXIT_FAILURE;}if(fclose(f))return EXIT_FAILURE;
    }
    if(timing_log){
        FILE *f=fopen(timing_log,"w");if(!f){perror("timing log");return EXIT_FAILURE;}
        fprintf(f,"schema,session,slot,deadline_ns,wake_ns,decision_ns,acquired_ns,receipt_ns,last_gate_ns,last_committed_gate_ns,finish_ns,cpu_ns,elapsed_ns,jitter_ns,steps,skipped_after,interrupts,early_wakes,wait_ok,wait_error,jitter_valid,timing_valid,completed,gate_flags\n");
        for(size_t j=0;j<timing_count;++j){timing_row_t *a=&timing_rows[j];
            fprintf(f,"1,%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRId64 ",%" PRIu64 ",%" PRIu64 ",%u,%u,%u,%d,%u,%u,%u,%u\n",jev_session,a->slot,a->deadline,a->wake,a->decision,a->acquired,a->receipt,a->last_gate,a->last_committed,a->finish,a->cpu,a->elapsed,a->jitter,a->steps,a->skipped_after,a->wait_interrupts,a->early_wakes,a->wait_ok,a->wait_error,a->jitter_valid,a->timing_valid,a->completed,a->gate_flags);
        }
        int failed=ferror(f);if(fclose(f)||failed)return EXIT_FAILURE;
    }
    if (runtime_error) {
        return EXIT_FAILURE;
    }
    if (g_stop_requested) {
        printf("Stopped by signal after %zu cycles.\n", cycles);
        return EXIT_SUCCESS;
    }
    if (run_mode == EVG_MODE_DIAGNOSTIC) {
        if (scheduled_slots == (size_t)requested_cycles) {
            printf("DIAGNOSTIC WINDOW COMPLETED: %zu batches executed, %" PRIu64
                   " release slots skipped; no catch-up bursts.\n", cycles, missed_cycles);
            if (missed_cycles != 0u || release_deadline_misses != 0u || cycle_overruns != 0u ||
                invalid_interarrival_observations != 0u || invalid_batch_timing_observations != 0u ||
                g_guardian_snapshot_failures != 0u) {
                printf("TIMING ACCEPTANCE NOT PASSED: release misses, overruns or invalid timing samples detected.\n");
                return 2;
            }
            printf("TIMING ACCEPTANCE PASSED: no release misses, overruns or invalid timing samples observed.\n");
            return EXIT_SUCCESS;
        }
    }
    if (cycles != (size_t)requested_cycles || scheduled_slots != (size_t)requested_cycles ||
        missed_cycles != 0u || release_deadline_misses != 0u || cycle_overruns != 0u ||
        invalid_interarrival_observations != 0u || invalid_batch_timing_observations != 0u) {
        fprintf(stderr, "RUNTIME BENCHMARK NOT PASSED: completed %zu batches and accounted for %zu / %" PRIu64 " release slots.\n",
                cycles, scheduled_slots, requested_cycles);
        return 2;
    }
    printf("RUNTIME BENCHMARK COMPLETED: all requested cycles executed without overrun.\n");
    return EXIT_SUCCESS;
}
