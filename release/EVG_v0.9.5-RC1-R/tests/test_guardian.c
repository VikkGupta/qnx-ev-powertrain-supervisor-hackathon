#include "evg_guardian.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
static int passed=0, failed=0;
#define CHECK(x) do { if(x) ++passed; else { ++failed; printf("FAIL line %d: %s\n",__LINE__,#x); } } while(0)
static evg_guardian_time_snapshot_t snap(uint64_t slot,uint64_t now) {
 evg_guardian_time_snapshot_t t;
 memset(&t,0,sizeof(t)); t.release_slot=slot;
 t.executed_batches=slot-1u; t.wake_monotonic_ns=now;
 return t;
}
int main(void) {
 evg_guardian_t g; evg_guard_result_t o;
 evg_guardian_time_snapshot_t t;
 evg_guard_advice_t a={30.0,40.0,1u,100u,7u,1};
 evg_guardian_init(&g,7u);
 t=snap(1u,100u);
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)==EVG_GUARD_NO_ADVICE);
 CHECK(o.front_nm==20.0 && o.rear_nm==20.0 && !o.advice_applied);
 t=snap(2u,200u);
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)==0u);
 CHECK(o.front_nm==30.0 && o.rear_nm==40.0 && o.advice_applied);
 t=snap(3u,300u); a.front_limit_nm=1000.0;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)&EVG_GUARD_REPLAY);
 CHECK(o.front_nm==50.0 && o.rear_nm==60.0 && !o.advice_applied);
 t=snap(4u,EVG_GUARDIAN_ADVICE_TTL_NS+301u); a.sequence=2u; a.receipt_monotonic_ns=200u;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)&EVG_GUARD_STALE_ADVICE);
 CHECK(!o.advice_applied);
 t=snap(5u,EVG_GUARDIAN_ADVICE_TTL_NS+302u); a.sequence=3u; a.receipt_monotonic_ns=t.wake_monotonic_ns; a.front_limit_nm=NAN;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)&EVG_GUARD_BAD_ADVICE);
 t=snap(6u,EVG_GUARDIAN_ADVICE_TTL_NS+303u);
 CHECK(evg_guardian_step(&g,&t,NAN,100,.5,25,NULL,&o)&EVG_GUARD_BAD_BASE);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(7u,EVG_GUARDIAN_ADVICE_TTL_NS+304u);
 CHECK(evg_guardian_step(&g,&t,100,100,.05,25,NULL,&o)&EVG_GUARD_PLANT_INHIBIT);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(8u,EVG_GUARDIAN_ADVICE_TTL_NS+305u); t.full_period_late=1;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)&EVG_GUARD_LATE_WAKE);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(9u,EVG_GUARDIAN_ADVICE_TTL_NS+306u);
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)==EVG_GUARD_NO_ADVICE);
 CHECK(o.front_nm==20.0 && o.rear_nm==20.0);
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)&EVG_GUARD_BAD_TIME);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(10u,EVG_GUARDIAN_ADVICE_TTL_NS+307u);
 CHECK(evg_guardian_step(&g,&t,-1000,-1000,.5,25,NULL,&o)==EVG_GUARD_NO_ADVICE);
 CHECK(o.front_nm==-20.0 && o.rear_nm==-20.0);
 t=snap(11u,EVG_GUARDIAN_ADVICE_TTL_NS+308u);
 CHECK(evg_guardian_step(&g,&t,0,0,.5,60,NULL,&o)&EVG_GUARD_PLANT_INHIBIT);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(12u,EVG_GUARDIAN_ADVICE_TTL_NS+309u);
 CHECK(evg_guardian_step(&g,&t,0,0,.5,25,NULL,NULL)==EVG_GUARD_BAD_BASE);
 /* Independent boundary/abuse vectors in fresh sessions. */
 evg_guardian_init(&g,9u);
 t=snap(1u,UINT64_C(1000000000));
 a=(evg_guard_advice_t){0.0,0.0,1u,t.wake_monotonic_ns-100u,9u,1};
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)==0u);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0);
 t=snap(2u,UINT64_C(1100000000));
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)==EVG_GUARD_STALE_ADVICE);
 CHECK(o.front_nm==20.0 && o.rear_nm==20.0);
 t=snap(3u,UINT64_C(1100000001));
 a.sequence=2u; a.receipt_monotonic_ns=t.wake_monotonic_ns;
 a.front_limit_nm=5000.0; a.rear_limit_nm=5000.0;
 CHECK(evg_guardian_step(&g,&t,1000,1000,.5,25,&a,&o)==0u);
 CHECK(o.front_nm==40.0 && o.rear_nm==40.0);
 t=snap(4u,UINT64_C(1100000002));
 CHECK(evg_guardian_step(&g,&t,-1000,-1000,.5,25,&a,&o)==0u);
 CHECK(o.front_nm==0.0 && o.rear_nm==0.0); /* reversal inhibits first */
 t=snap(5u,UINT64_C(1100000003));
 CHECK(evg_guardian_step(&g,&t,-1000,-1000,.5,25,&a,&o)==0u);
 CHECK(o.front_nm==-20.0 && o.rear_nm==-20.0);
 t=snap(6u,UINT64_C(1100000004));
 a.sequence=3u; a.receipt_monotonic_ns=t.wake_monotonic_ns+1u;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,&a,&o)==EVG_GUARD_STALE_ADVICE);
 t=snap(7u,UINT64_C(1100000005)); t.executed_batches=5u; t.skipped_slots=1u;
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)==EVG_GUARD_NO_ADVICE);
 CHECK(o.front_nm==20.0 && o.rear_nm==20.0);
 t=snap(8u,UINT64_C(1100000006));
 CHECK(evg_guardian_step(&g,&t,100,100,.5,25,NULL,&o)==EVG_GUARD_NO_ADVICE);
 CHECK(o.front_nm==40.0 && o.rear_nm==40.0);
 printf("EVG guardian: %d PASS, %d FAIL\n",passed,failed);
 return failed?1:0;
}
