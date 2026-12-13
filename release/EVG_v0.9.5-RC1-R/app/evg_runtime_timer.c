#define _POSIX_C_SOURCE 200809L
#ifdef __QNXNTO__
#define _QNX_SOURCE
#endif
#include "evg_runtime_timer.h"
#include <errno.h>
#include <string.h>
#include <time.h>
#ifdef __QNXNTO__
#include <sys/neutrino.h>
#endif
#define NS_PER_SEC UINT64_C(1000000000)
#define MAX_EARLY_RETRIES 8u
const char *evg_timer_name(evg_timer_mode_t mode) {
    switch(mode) { case EVG_TIMER_POSIX:return "posix"; case EVG_TIMER_NATIVE:return "qnx-native"; case EVG_TIMER_HRT:return "qnx-hrt"; default:return "invalid"; }
}
int evg_timer_parse(const char *text, evg_timer_mode_t *mode) {
    if (!text || !mode) return 0;
    for (int i=EVG_TIMER_POSIX;i<=EVG_TIMER_HRT;++i) {
        if (!strcmp(text,evg_timer_name((evg_timer_mode_t)i))) { *mode=(evg_timer_mode_t)i; return 1; }
    }
    return 0;
}
int evg_timer_init(evg_timer_t *timer,const evg_timer_ops_t *ops) {
    if (!timer || !ops || !ops->sleep_abs || !ops->now || timer->mode<EVG_TIMER_POSIX || timer->mode>EVG_TIMER_HRT) return EINVAL;
    if (timer->mode!=EVG_TIMER_POSIX && !ops->native_supported) return ENOTSUP;
    if (timer->mode==EVG_TIMER_HRT) {
        if (!ops->tolerance || !timer->tolerance_ns || timer->tolerance_ns>UINT64_C(1000000)) return EINVAL;
        return ops->tolerance(timer->tolerance_ns,&timer->previous_tolerance_ns);
    }
    return 0;
}
int evg_timer_wait(const evg_timer_t *timer,const evg_timer_ops_t *ops,uint64_t deadline,const volatile sig_atomic_t *stop,evg_timer_observation_t *obs) {
    int rc;
    if (!obs) return EINVAL;
    memset(obs,0,sizeof(*obs));
    if (!timer || !ops || !ops->sleep_abs || !ops->now || !stop || !deadline || timer->mode<EVG_TIMER_POSIX || timer->mode>EVG_TIMER_HRT) return obs->error=EINVAL;
    if (timer->mode!=EVG_TIMER_POSIX && !ops->native_supported) return obs->error=ENOTSUP;
    for (;;) {
        if (*stop) return obs->error=ECANCELED;
        if (timer->mode==EVG_TIMER_HRT) {
            if (!ops->tolerance) return obs->error=EINVAL;
            rc=ops->tolerance(timer->tolerance_ns,NULL);
            if (rc) return obs->error=rc;
        }
        rc=ops->sleep_abs(timer->mode,deadline);
        if (rc==EINTR) { ++obs->interrupts; continue; }
        if (rc) return obs->error=rc;
        if (*stop) return obs->error=ECANCELED;
        rc=ops->now(&obs->wake_ns);
        if (rc) return obs->error=rc;
        if (obs->wake_ns>=deadline) return 0;
        if (++obs->early_wakes>=MAX_EARLY_RETRIES) return obs->error=EIO;
    }
}
static int system_now(uint64_t *ns) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return errno;
    if (t.tv_sec<0 || t.tv_nsec<0 || t.tv_nsec>=1000000000L || (uint64_t)t.tv_sec>(UINT64_MAX-(uint64_t)t.tv_nsec)/NS_PER_SEC) return EOVERFLOW;
    *ns=(uint64_t)t.tv_sec*NS_PER_SEC+(uint64_t)t.tv_nsec;
    return 0;
}
static int system_tolerance(uint64_t ns,uint64_t *previous) {
#ifdef __QNXNTO__
    return TimerTimeout(CLOCK_MONOTONIC,TIMER_TOLERANCE,NULL,&ns,previous)==-1?errno:0;
#else
    (void)ns;(void)previous;return ENOTSUP;
#endif
}
static int system_sleep(evg_timer_mode_t mode,uint64_t deadline) {
#ifdef __QNXNTO__
    if(mode!=EVG_TIMER_POSIX) return TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_NANOSLEEP|TIMER_ABSTIME,NULL,&deadline,NULL)==-1?errno:0;
#else
    if(mode!=EVG_TIMER_POSIX) return ENOTSUP;
#endif
    const uint64_t sec=deadline/NS_PER_SEC;
    struct timespec t={(time_t)sec,(long)(deadline%NS_PER_SEC)};
    if (t.tv_sec<0 || (uint64_t)t.tv_sec!=sec) return EOVERFLOW;
    return clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,NULL);
}
const evg_timer_ops_t evg_system_timer_ops={
#ifdef __QNXNTO__
    1,
#else
    0,
#endif
    system_tolerance,system_sleep,system_now
};
