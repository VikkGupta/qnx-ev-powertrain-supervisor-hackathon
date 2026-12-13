#include "../app/evg_runtime_timer.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
static volatile sig_atomic_t stop;
static unsigned sleeps,tols,reads;
static int deny, sleep_error, now_error, interrupt_once, stop_during, always_early, first_early;
static uint64_t want, observed;
static evg_timer_mode_t expected;
static int tolerance(uint64_t n,uint64_t *prev){assert(n==10000);++tols;if(prev)*prev=123;return deny?EPERM:0;}
static int sleep_abs(evg_timer_mode_t mode,uint64_t d){assert(mode==expected);assert(d==want);++sleeps;if(stop_during){stop=1;return EINTR;}if(interrupt_once&&sleeps==1)return EINTR;return sleep_error;}
static int now(uint64_t *n){++reads;if(now_error)return now_error;*n=(always_early||(first_early&&reads==1))?want-1:observed;return 0;}
static void reset(void){stop=0;sleeps=tols=reads=0;deny=sleep_error=now_error=interrupt_once=stop_during=always_early=first_early=0;want=100000000;observed=want;expected=EVG_TIMER_HRT;}
#define CHECK(x) do { if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;} ++passed; } while(0)
int main(void){
 unsigned passed=0;evg_timer_t t={EVG_TIMER_HRT,10000,0};evg_timer_observation_t o;evg_timer_ops_t ops={1,tolerance,sleep_abs,now};evg_timer_mode_t mode;
 reset();CHECK(evg_timer_parse("posix",&mode)&&mode==EVG_TIMER_POSIX);CHECK(evg_timer_parse("qnx-native",&mode)&&mode==EVG_TIMER_NATIVE);CHECK(evg_timer_parse("qnx-hrt",&mode)&&mode==EVG_TIMER_HRT);CHECK(!evg_timer_parse("bad",&mode));
 CHECK(evg_timer_init(&t,&ops)==0&&t.previous_tolerance_ns==123&&tols==1);
 deny=1;CHECK(evg_timer_init(&t,&ops)==EPERM);CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==EPERM&&sleeps==0);
 reset();ops.native_supported=0;CHECK(evg_timer_init(&t,&ops)==ENOTSUP);CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==ENOTSUP&&sleeps==0);ops.native_supported=1;
 t.tolerance_ns=0;CHECK(evg_timer_init(&t,&ops)==EINVAL);t.tolerance_ns=10000;
 reset();CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&o.wake_ns==want&&tols==1&&sleeps==1);
 reset();observed=want+10000000;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&o.wake_ns==observed); /* guardian owns lateness */
 reset();interrupt_once=1;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&o.interrupts==1&&tols==2&&sleeps==2);
 reset();first_early=1;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&o.early_wakes==1&&sleeps==2&&o.wake_ns==want);
 reset();always_early=1;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==EIO&&o.early_wakes==8);
 reset();stop=1;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==ECANCELED&&sleeps==0);
 reset();stop_during=1;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==ECANCELED&&o.interrupts==1&&sleeps==1);
 reset();sleep_error=EINVAL;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==EINVAL&&reads==0);
 reset();now_error=EIO;CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==EIO&&sleeps==1);
 reset();expected=EVG_TIMER_POSIX;t.mode=expected;CHECK(evg_timer_init(&t,&ops)==0&&tols==0);CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&tols==0);
 reset();expected=EVG_TIMER_NATIVE;t.mode=expected;CHECK(evg_timer_init(&t,&ops)==0&&tols==0);CHECK(evg_timer_wait(&t,&ops,want,&stop,&o)==0&&tols==0);
 CHECK(evg_timer_wait(&t,&ops,0,&stop,&o)==EINVAL);
 printf("PASS runtime timer: %u checks (mock operations; not QNX timing evidence)\n",passed);return 0;
}
