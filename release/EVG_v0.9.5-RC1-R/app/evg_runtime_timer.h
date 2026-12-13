#ifndef EVG_RUNTIME_TIMER_H
#define EVG_RUNTIME_TIMER_H
#include <stdint.h>
#include <signal.h>
typedef enum { EVG_TIMER_POSIX, EVG_TIMER_NATIVE, EVG_TIMER_HRT } evg_timer_mode_t;
typedef struct { evg_timer_mode_t mode; uint64_t tolerance_ns, previous_tolerance_ns; } evg_timer_t;
typedef struct { uint64_t wake_ns; unsigned interrupts, early_wakes; int error; } evg_timer_observation_t;
/* Operations return positive errno values on failure, zero on success. */
typedef struct { int native_supported; int (*tolerance)(uint64_t,uint64_t *); int (*sleep_abs)(evg_timer_mode_t,uint64_t); int (*now)(uint64_t *); } evg_timer_ops_t;
const char *evg_timer_name(evg_timer_mode_t mode);
int evg_timer_parse(const char *text, evg_timer_mode_t *mode);
int evg_timer_init(evg_timer_t *timer, const evg_timer_ops_t *ops);
/* Returns 0 on success, ECANCELED on requested stop, errno otherwise.
 * Absolute deadline is never advanced by retry. */
int evg_timer_wait(const evg_timer_t *timer, const evg_timer_ops_t *ops,uint64_t deadline,const volatile sig_atomic_t *stop,evg_timer_observation_t *obs);
extern const evg_timer_ops_t evg_system_timer_ops;
#endif
