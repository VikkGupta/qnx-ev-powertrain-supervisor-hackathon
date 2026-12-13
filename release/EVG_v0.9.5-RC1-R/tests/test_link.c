#include "evg_link.h"
#include "../reference/link_vectors.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
static unsigned count=0,fail=0;
#define T(name,cond) do{++count;if(!(cond)){++fail;printf("FAIL %s\n",name);}else printf("PASS %s\n",name);}while(0)
int main(void){
 evg_link_t l;evg_advisory_t a;evg_split_preference_t p;evg_lease_t lease;
 evg_observation_t o={7,11,1000000000,{1200,15,399,399,.8,25,.95,0,50,75},0};unsigned char ob[EVG_OBS_BYTES],ad[EVG_ADV_BYTES+1];
 T("observation golden bytes",evg_encode_observation(&o,ob)&&!memcmp(ob,observation_vector,sizeof ob));
 T("advisory golden bytes",evg_decode_advisory(advisory_vector,sizeof advisory_vector,&a)&&a.session==7&&a.seq==5&&a.source==11&&a.beta==.35&&a.status==1);
 T("length short",!evg_decode_advisory(advisory_vector,79,&a));T("length long",!evg_decode_advisory(advisory_vector,81,&a));
 memcpy(ad,advisory_vector,80);ad[4]=1;T("version",!evg_decode_advisory(ad,80,&a));ad[4]=0;ad[32]^=1;T("hash",!evg_decode_advisory(ad,80,&a));ad[32]^=1;ad[79]=1;T("reserved",!evg_decode_advisory(ad,80,&a));ad[79]=0;ad[72]=9;T("status",!evg_decode_advisory(ad,80,&a));ad[72]=1;
 memset(ad+64,0,8);ad[64]=0x7f;ad[65]=0xf8;T("NaN",!evg_decode_advisory(ad,80,&a));ad[64]=0x40;ad[65]=0;T("out of range",!evg_decode_advisory(ad,80,&a));
 evg_link_init(&l,7);T("unsent source rejected",!evg_link_accept(&l,advisory_vector,80,1000000001));T("record source",evg_link_record(&l,&o));T("duplicate observation rejected",!evg_link_record(&l,&o));
 T("future observation rejected",!evg_link_accept(&l,advisory_vector,80,999999999));T("stale source rejected",!evg_link_accept(&l,advisory_vector,80,1100000001));
 memcpy(ad,advisory_vector,80);ad[15]=8;T("foreign session",!evg_link_accept(&l,ad,80,1000000001));ad[15]=7;ad[31]=12;T("unknown source",!evg_link_accept(&l,ad,80,1000000001));ad[31]=11;
 T("valid",evg_link_accept(&l,ad,80,1000000001));T("selected",evg_link_preference(&l,1000000002,1200,&p,&lease)&&p.beta==.35);
 T("duplicate no refresh",!evg_link_accept(&l,ad,80,1050000000)&&l.lease.receipt==1000000001);
 ad[23]=4;T("reordered",!evg_link_accept(&l,ad,80,1050000000));ad[23]=6;
 T("source equality",evg_lease_fresh(&lease,1100000000,1200));T("source plus one",!evg_lease_fresh(&lease,1100000001,1200));
 {evg_dispatch_result_t g={20,30,0,0};T("gate equality retains authority",!evg_link_gate(&lease,1,1100000000,1200,&g)&&g.front_nm==20&&g.rear_nm==30);
  T("gate expired zero",evg_link_gate(&lease,1,1100000001,1200,&g)&&g.front_nm==0&&g.rear_nm==0&&(g.flags&EVG_AUTH_ADVICE));
  g=(evg_dispatch_result_t){0,0,EVG_AUTH_DEADLINE,1};T("gate preserves strict stop",evg_link_gate(&lease,1,1100000001,1200,&g)&&g.stop&&(g.flags&EVG_AUTH_DEADLINE));
  g=(evg_dispatch_result_t){20,30,0,0};T("gate invalid clock zero",evg_link_gate(&lease,0,0,1200,&g)&&g.front_nm==0&&g.rear_nm==0);
 }T("future receipt",!evg_lease_fresh(&lease,1000000000,1200));T("changed demand",!evg_lease_fresh(&lease,1000000002,-1200));
 T("expired fallback",!evg_link_preference(&l,1100000001,1200,&p,&lease)&&p.status==EVG_PREF_ABSENT&&p.beta==.5);
 ad[72]=2;T("explicit infeasible replaces lease",evg_link_accept(&l,ad,80,1050000000)&&!evg_link_preference(&l,1050000001,1200,&p,&lease));
 ad[72]=1;ad[23]=7;T("new seq clock regression",!evg_link_accept(&l,ad,80,1049999999));
 o.id=16+11;o.acquired=1050000000;T("ring overwrite",evg_link_record(&l,&o));T("evicted source",!evg_link_accept(&l,ad,80,1050000001));ad[31]=27;T("new source",evg_link_accept(&l,ad,80,1050000001));ad[23]=8;ad[31]=11;T("old source even newer seq",!evg_link_accept(&l,ad,80,1050000002));
 o.id=28;o.quality=1;T("bad quality not recorded",!evg_link_record(&l,&o));o.value[0]=NAN;T("nonfinite observation not encoded",!evg_encode_observation(&o,ob));
 printf("Link: %u/%u passed\n",count-fail,count);return fail!=0;
}
