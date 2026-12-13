#include "evg_link.h"
#include "evg_plant_parameters.h"
#include "../reference/link_vectors.h"
#include "../reference/link_v2_vector.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
static unsigned count=0,fail=0;
#define T(name,cond) do{++count;if(!(cond)){++fail;printf("FAIL %s\n",name);}else printf("PASS %s\n",name);}while(0)
int main(void){
 evg_link_t l;evg_lease_t lease;evg_split_preference_t p;evg_dispatch_result_t auth;
 evg_observation_t o={7,11,1000000000,{1200,15,399,399,.8,25,.95,0,50,75},0};
 evg_measurement_t m={50000000,49000000,{50,75,399,399,20500,31200,53200,70,760,250000,140000},0};
 unsigned char ob[EVG_OBS_V2_BYTES],ad[EVG_ADV_BYTES];
 T("v2 encode",evg_encode_observation_v2(&o,&m,ob)&&!memcmp(ob,observation_v2_vector,sizeof ob));
 m.measurement_ns=m.model_ns;T("reject same model measurement timestamp",!evg_encode_observation_v2(&o,&m,ob));m.measurement_ns=49000000;
 m.value[0]=NAN;T("reject nonfinite",!evg_encode_observation_v2(&o,&m,ob));m.value[0]=50;
 memcpy(ad,advisory_vector,sizeof ad);evg_link_init(&l,7);l.version=2;
 T("source ring record",evg_link_record(&l,&o));T("v1 not accepted on v2 link",!evg_link_accept(&l,ad,sizeof ad,1000000001));ad[5]=2;
 T("v2 accepted",evg_link_accept(&l,ad,sizeof ad,1000000001));
 T("bounded change inclusive",evg_link_preference(&l,1000000002,1310,&p,&lease)&&p.beta==.35);
 T("bounded change outside",!evg_lease_fresh(&lease,1000000002,1310.00001));
 T("sign transition",!evg_lease_fresh(&lease,1000000002,-1200));
 T("zero transition",!evg_lease_fresh(&lease,1000000002,0));
 T("nonfinite demand",!evg_lease_fresh(&lease,1000000002,NAN));
 T("TTL inclusive",evg_lease_fresh(&lease,1100000000,1200));
 T("TTL +1 rejects",!evg_lease_fresh(&lease,1100000001,1200));
 auth=(evg_dispatch_result_t){20,30,0,0};T("expired lease zeros dispatch",evg_link_gate(&lease,1,1100000001,1200,&auth)&&auth.front_nm==0&&auth.rear_nm==0);
 ad[23]=6;T("same source higher sequence cannot refresh",!evg_link_accept(&l,ad,sizeof ad,1050000000));
 o.id=12;o.acquired=1050000000;o.value[0]=0;T("new source",evg_link_record(&l,&o));ad[31]=12;
 T("new advice",evg_link_accept(&l,ad,sizeof ad,1050000001));T("deadband",evg_link_preference(&l,1050000002,5,&p,&lease));T("deadband exit",!evg_lease_fresh(&lease,1050000002,5.0001));
 ad[23]=7;ad[79]=1;T("reserved reject",!evg_link_accept(&l,ad,sizeof ad,1050000002));
 evg_link_init(&l,7);T("v2 rejected on v1 link",!evg_link_accept(&l,ad,sizeof ad,1050000002));
 /* T02-style lease boundary: slot end, NOT decision + period. */
 evg_link_init(&l,7);l.version=2;
 l.lease=(evg_lease_t){5,11,1000000000,1000000001,700,.35,EVG_PREF_VALID,2};
 const evg_lease_t saved=l.lease;
 T("slot end TTL equality",evg_link_batch_preference(&l,1090000001,700,1090000000,10000000,&p,&lease)==EVG_LINK_SELECTED&&lease.seq==5&&p.beta==.35);
 T("slot end TTL plus one",evg_link_batch_preference(&l,1090000002,700,1090000001,10000000,&p,&lease)==EVG_LINK_HORIZON_REJECT&&p.status==EVG_PREF_ABSENT&&p.beta==.5&&!lease.seq&&!lease.source&&!lease.acquired&&!lease.receipt);
 T("T02 17us lease remaining",evg_link_batch_preference(&l,1099983000,700,1095000000,10000000,&p,&lease)==EVG_LINK_HORIZON_REJECT&&!lease.seq);
 T("decision at slot end",evg_link_batch_preference(&l,1100000000,700,1090000000,10000000,&p,&lease)==EVG_LINK_ABSENT&&!lease.seq);
 T("already expired absent",evg_link_batch_preference(&l,1100000001,700,1100000000,10000000,&p,&lease)==EVG_LINK_ABSENT);
 T("no renewal of stored lease",!memcmp(&saved,&l.lease,sizeof saved));
 T("decision before release",evg_link_batch_preference(&l,1000000002,700,1000000003,10000000,&p,&lease)==EVG_LINK_ABSENT);
 T("zero period",evg_link_batch_preference(&l,1000000002,700,1000000001,0,&p,&lease)==EVG_LINK_ABSENT);
 T("incompatible demand",evg_link_batch_preference(&l,1000000002,-700,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT);
 T("null link clears output",evg_link_batch_preference(NULL,1000000002,700,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT&&!lease.seq);
 l.lease.receipt=1000000003;T("future receipt",evg_link_batch_preference(&l,1000000002,700,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT);
 l.lease=saved;l.lease.receipt=l.lease.acquired-1;T("inverted timestamps",evg_link_batch_preference(&l,1000000002,700,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT);
 l.lease=saved;l.lease.status=EVG_PREF_INFEASIBLE;T("infeasible advice",evg_link_batch_preference(&l,1000000002,700,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT);
 l.lease=saved;l.lease.acquired=UINT64_MAX-50000000;l.lease.receipt=l.lease.acquired+1;
 T("slot arithmetic overflow",evg_link_batch_preference(&l,UINT64_MAX-2,700,UINT64_MAX-3,10000000,&p,&lease)==EVG_LINK_ABSENT&&!lease.seq);
 T("near uint64 valid subtraction",evg_link_batch_preference(&l,UINT64_MAX-20000000,700,UINT64_MAX-20000001,10000000,&p,&lease)==EVG_LINK_SELECTED);
 l.lease=saved;l.lease.version=1;
 T("v1 exact-demand valid horizon",evg_link_batch_preference(&l,1000000002,700,1000000001,10000000,&p,&lease)==EVG_LINK_SELECTED);
 T("v1 mismatch",evg_link_batch_preference(&l,1000000002,701,1000000001,10000000,&p,&lease)==EVG_LINK_ABSENT);
 l.lease=saved;
 unsigned mismatches=0;
 for(uint64_t a=0;a<=110000000;a+=100003){
    uint64_t now=saved.acquired+1+a,release=now-1,end=release+10000000;
    int expected=now-saved.acquired>100000000?EVG_LINK_ABSENT:end-saved.acquired>100000000?EVG_LINK_HORIZON_REJECT:EVG_LINK_SELECTED;
    if(evg_link_batch_preference(&l,now,700,release,10000000,&p,&lease)!=expected)++mismatches;
 }
 T("1100 age points against independent arithmetic",mismatches==0);
 evg_plant_t plant;evg_guardian_t guardian;evg_guard_result_t guard;evg_guardian_time_snapshot_t snap;evg_allocation_t alloc;
 T("reproducer plant init",evg_plant_init_default(&plant)==0);
 evg_guardian_init(&guardian,1);guardian.previous_front_nm=700*.35/(9*.97);guardian.previous_rear_nm=700*.65/(9*.97);
 T("reproducer scheduled slot",evg_guardian_make_time_snapshot(1,0,0,1099983000,1095000000,10000000,&snap));
 T("legacy selects near expiry",evg_link_preference(&l,1099983000,700,&p,&lease));
 auth=(evg_dispatch_result_t){20,30,0,0};T("legacy expiry zeroes command",evg_link_gate(&lease,1,1100072000,700,&auth)&&!auth.front_nm&&!auth.rear_nm);
 T("RC1 selects absent fallback",evg_link_batch_preference(&l,1099983000,700,1095000000,10000000,&p,&lease)==EVG_LINK_HORIZON_REJECT);
 T("real allocator fallback preserves feasible 700Nm",evg_allocate_guarded(&plant,&guardian,&snap,700,.95,0,&p,&alloc,&guard)==0&&(alloc.flags&EVG_ALLOC_FALLBACK)&&fabs(alloc.delivered_wheel_nm-700)<1e-8);
 auth=evg_dispatch_check(&guard,&snap,0,10000000,1099983000,1,1100072000,1);
 T("fallback survives former expiry point",!auth.stop&&!auth.flags&&!evg_link_gate(&lease,1,1100072000,700,&auth)&&fabs((auth.front_nm+auth.rear_nm)*9*.97-700)<1e-8);
 auth=evg_dispatch_check(&guard,&snap,0,10000000,1099983000,1,1105000000,1);
 T("deadline still stops fallback",auth.stop&&(auth.flags&EVG_AUTH_DEADLINE)&&!auth.front_nm&&!auth.rear_nm);
 /* Archived T02 slot 401, including actual previous command and speed. */
 l.lease=(evg_lease_t){391,391,UINT64_C(52918934564301),UINT64_C(52919004771009),690,.35,EVG_PREF_VALID,2};
 evg_plant_init_default(&plant);plant.state[EVG_X_VX]=14.372662460306419;
 evg_guardian_init(&guardian,1);guardian.previous_front_nm=28.024054982817866;guardian.previous_rear_nm=52.044673539518904;
 T("recorded T02 legacy admission",evg_link_preference(&l,UINT64_C(52919034547649),700,&p,&lease));
 T("recorded T02 RC1 rejection",evg_link_batch_preference(&l,UINT64_C(52919034547649),700,UINT64_C(52919033863160),10000000,&p,&lease)==EVG_LINK_HORIZON_REJECT);
 T("recorded T02 slot snapshot",evg_guardian_make_time_snapshot(401,400,0,UINT64_C(52919034353552),UINT64_C(52919033863160),10000000,&snap));
 T("T02 feasible fallback with recorded command and speed",evg_allocate_guarded(&plant,&guardian,&snap,700,.95,0,&p,&alloc,&guard)==0&&(alloc.flags&EVG_ALLOC_FALLBACK)&&fabs(alloc.delivered_wheel_nm-700)<1e-8);
 auth=evg_dispatch_check(&guard,&snap,0,10000000,UINT64_C(52919034547649),1,UINT64_C(52919034636538),1);
 T("T02 replay of last sampled dispatch",!auth.stop&&!auth.flags&&!evg_link_gate(&lease,1,UINT64_C(52919034636538),700,&auth)&&fabs((auth.front_nm+auth.rear_nm)*9*.97-700)<1e-8);
 printf("Link v2: %u/%u passed\n",count-fail,count);return fail!=0;
}
