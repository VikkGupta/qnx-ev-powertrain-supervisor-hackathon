#include "evg_dispatch.h"
#include <stdio.h>
#include <stdint.h>
static unsigned pass,fail;
static void check(const char *n,int ok){if(ok)++pass;else ++fail;printf("%s %s\n",ok?"PASS":"FAIL",n);}
int main(void){
 evg_guard_result_t c={50.,-75.,0u,1};evg_guardian_time_snapshot_t t={0};evg_dispatch_result_t a;
 const uint64_t P=10000000u, W=1000000000u, R=W-95000000u;
 t.release_slot=1;t.wake_monotonic_ns=W;t.scheduled_monotonic_ns=W;
 #define DO(now,receipt,prior,ok,strict) evg_dispatch_check(&c,&t,receipt,P,prior,ok,now,strict)
 #define EQ(a,f,r,fl,st) ((a).front_nm==(f)&&(a).rear_nm==(r)&&(a).flags==(fl)&&(a).stop==(st))
 a=DO(W,R,W,1,0);check("AUTH-valid-signs",EQ(a,50.,-75.,0,0));
 a=DO(W+4999999,R,W,1,0);check("AUTH-ttl-minus1",EQ(a,50.,-75.,0,0));
 a=DO(W+5000000,R,W,1,0);check("AUTH-ttl-equality",EQ(a,50.,-75.,0,0));
 a=DO(W+5000001,R,W,1,0);check("AUTH-ttl-plus1",EQ(a,0.,0.,2,0));
 a=DO(W+5000001,R,W,1,1);check("AUTH-advice-strict-zero",EQ(a,0.,0.,2,0));
 a=DO(W+P-1,W,W,1,0);check("AUTH-deadline-minus1",EQ(a,50.,-75.,0,0));
 a=DO(W+P,W,W,1,0);check("AUTH-deadline-equality",EQ(a,0.,0.,1,0));
 a=DO(W+P+1,W,W,1,0);check("AUTH-deadline-plus1",EQ(a,0.,0.,1,0));
 a=DO(W+P,W,W,1,1);check("AUTH-strict-stop",EQ(a,0.,0.,1,1));
 a=DO(W+P,R,W,1,1);check("AUTH-combined-strict",EQ(a,0.,0.,3,1));
 a=DO(W+P,R,W,1,0);check("AUTH-combined-diag",EQ(a,0.,0.,3,0));
 a=DO(W,W+1,W,1,0);check("AUTH-future-receipt",EQ(a,0.,0.,2,0));
 a=DO(W-1,R,W,1,0);check("AUTH-clock-before-wake",EQ(a,0.,0.,4,1));
 a=DO(W+1,R,W+2,1,0);check("AUTH-clock-regression",EQ(a,0.,0.,4,1));
 a=DO(0,R,W,0,0);check("AUTH-clock-failure",EQ(a,0.,0.,4,1));
 c.advice_applied=0;a=DO(W+P-1,0,W,1,0);check("AUTH-no-advice",EQ(a,50.,-75.,0,0));
 c.flags=EVG_GUARD_PLANT_INHIBIT;a=DO(W,0,W,1,0);check("AUTH-mandatory-inhibit",EQ(a,0.,0.,0,0));
 c.flags=EVG_GUARD_LATE_WAKE;a=DO(W,0,W,1,0);check("AUTH-late-inhibit",EQ(a,0.,0.,0,0));
 c.flags=EVG_GUARD_BAD_BASE;a=DO(W,0,W,1,0);check("AUTH-invalid-candidate",EQ(a,0.,0.,8,1));
 c.flags=0;c.front_nm=NAN;a=DO(W,0,W,1,0);check("AUTH-nonfinite-candidate",EQ(a,0.,0.,8,1));
 c.front_nm=50.;t.scheduled_monotonic_ns=UINT64_MAX-2;t.wake_monotonic_ns=UINT64_MAX-1;a=DO(UINT64_MAX,0,UINT64_MAX-1,1,0);check("AUTH-overflow-safe",EQ(a,50.,-75.,0,0));
 a=evg_dispatch_check(&c,NULL,0,P,0,1,W,0);check("AUTH-null-time",EQ(a,0.,0.,8,1));
 a=evg_dispatch_check(&c,&t,0,0,0,1,W,0);check("AUTH-zero-period",EQ(a,0.,0.,8,1));
 printf("EVG dispatch: %u PASS, %u FAIL\n",pass,fail);return fail!=0;
}
