#include <stdio.h>
#include <stdint.h>
#include "evg_guardian_time.h"
static unsigned passes, fails;
static void check(const char *n, int v) { if(v) ++passes; else { ++fails; printf("FAIL: %s\n",n); } }
int main(void) {
 evg_guardian_time_snapshot_t s;
 const uint64_t p=UINT64_C(10000000);
 check("first release",evg_guardian_make_time_snapshot(1,0,0,10000000,10000000,p,&s));
 check("first snapshot",s.release_slot==1 && s.simulated_time_ns==0 && !s.full_period_late);
 check("normal release",evg_guardian_make_time_snapshot(3,2,0,30000000,30000000,p,&s));
 check("normal simulated time",s.simulated_time_ns==20000000);
 check("skipped release",evg_guardian_make_time_snapshot(5,3,1,55000000,50000000,p,&s));
 check("skipped not simulated",s.simulated_time_ns==30000000 && s.skipped_slots==1);
 check("late exact boundary",evg_guardian_make_time_snapshot(5,3,1,60000000,50000000,p,&s) && s.full_period_late);
 check("early wake clamped",evg_guardian_make_time_snapshot(5,3,1,49999999,50000000,p,&s) && s.release_lateness_ns==0);
 check("invalid slot zero",!evg_guardian_make_time_snapshot(0,0,0,0,0,p,&s));
 check("invalid zero period",!evg_guardian_make_time_snapshot(1,0,0,0,0,0,&s));
 check("invalid count exceeds prior slots",!evg_guardian_make_time_snapshot(2,2,0,0,0,p,&s));
 check("invalid count sum exceeds prior slots",!evg_guardian_make_time_snapshot(2,1,1,0,0,p,&s));
 check("overflow simulation time",!evg_guardian_make_time_snapshot(UINT64_MAX,UINT64_MAX/2,0,0,0,p,&s));
 check("null snapshot",!evg_guardian_make_time_snapshot(1,0,0,0,0,p,0));
 check("fresh boundary",evg_guardian_local_advice_fresh(200,100,100));
 check("stale just beyond boundary",!evg_guardian_local_advice_fresh(201,100,100));
 check("future receipt rejected",!evg_guardian_local_advice_fresh(99,100,100));
 check("fresh same instant",evg_guardian_local_advice_fresh(100,100,0));
 printf("EVG guardian timebase: %u PASS, %u FAIL\n",passes,fails);
 return fails ? 1:0;
}
