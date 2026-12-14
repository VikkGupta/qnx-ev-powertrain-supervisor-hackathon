#ifndef LAB_TIMING_H
#define LAB_TIMING_H
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/syspage.h>
#endif
#define NS UINT64_C(1000000000)
#define PERIOD UINT64_C(10000000)
static inline void fail(const char *s) { perror(s); exit(1); }
static inline uint64_t now_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) fail("clock_gettime");
    return (uint64_t)t.tv_sec * NS + (uint64_t)t.tv_nsec;
}
static inline uint64_t counter(void) {
#ifdef __QNXNTO__
    return ClockCycles();
#else
    return now_ns(); /* POSIX host substitute; not QNX evidence */
#endif
}
static inline uint64_t counter_hz(void) {
#ifdef __QNXNTO__
    return SYSPAGE_ENTRY(qtime)->cycles_per_sec;
#else
    return NS;
#endif
}
static inline void wait_until(uint64_t release, int hrt) {
    int rc;
    unsigned early = 0;
    do {
#ifdef __QNXNTO__
        if (hrt) {
            uint64_t tolerance = 100000;
            if (TimerTimeout(CLOCK_MONOTONIC, TIMER_TOLERANCE, NULL, &tolerance, NULL) == -1) fail("TimerTimeout tolerance");
        }
        rc = TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_NANOSLEEP | TIMER_ABSTIME, NULL, &release, NULL) == -1 ? errno : 0;
#else
        if (hrt) { errno = ENOTSUP; fail("QNX HRT requires QNX"); }
        struct timespec t = {(time_t)(release / NS), (long)(release % NS)};
        rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
#endif
        if (rc && rc != EINTR) { errno = rc; fail("absolute wait"); }
        if (rc == 0 && now_ns() >= release) return;
        if (++early >= 100) { errno = EIO; fail("wait retry limit"); }
    } while (1);
}
#endif
