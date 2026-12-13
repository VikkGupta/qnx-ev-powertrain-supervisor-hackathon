#define _POSIX_C_SOURCE 200809L
#if defined(__QNXNTO__)
#define _QNX_SOURCE
#endif
#include "evg_link.h"
#include "evg_model_config.h"
#include <string.h>
#include <math.h>
#include <float.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#if DBL_MANT_DIG != 53 || DBL_MAX_EXP != 1024
#error binary64 required
#endif
typedef char evg_double_size[(sizeof(double)==8)?1:-1];
static void put64(unsigned char *p,uint64_t x){unsigned i;for(i=0;i<8;i++)p[i]=(unsigned char)(x>>(56-8*i));}
static uint64_t get64(const unsigned char *p){unsigned i;uint64_t x=0;for(i=0;i<8;i++)x=(x<<8)|p[i];return x;}
static void putdouble(unsigned char *p,double d){uint64_t u;memcpy(&u,&d,8);put64(p,u);}
static double getdouble(const unsigned char *p){uint64_t u=get64(p);double d;memcpy(&d,&u,8);return d;}
static unsigned hex(char c){return c>='0'&&c<='9'?(unsigned)(c-'0'):(unsigned)(c-'a'+10);}
static void hash(unsigned char *p){unsigned i;const char *h=EVG_CONFIG_SHA256;for(i=0;i<32;i++)p[i]=(unsigned char)(16*hex(h[2*i])+hex(h[2*i+1]));}
static void header(unsigned char *p,unsigned kind){memcpy(p,"EVG2",4);p[4]=0;p[5]=1;p[6]=0;p[7]=(unsigned char)kind;}
int evg_encode_observation(const evg_observation_t *o,unsigned char *p){unsigned i;if(!o||!p||!o->session||!o->id||!o->acquired)return 0;for(i=0;i<10;i++)if(!isfinite(o->value[i]))return 0;header(p,1);put64(p+8,o->session);put64(p+16,o->id);put64(p+24,o->acquired);hash(p+32);for(i=0;i<10;i++)putdouble(p+64+8*i,o->value[i]);for(i=0;i<4;i++)p[144+i]=(unsigned char)(o->quality>>(24-8*i));return 1;}
int evg_encode_observation_v2(const evg_observation_t *o,const evg_measurement_t *m,unsigned char *p){unsigned i;if(!m||m->quality>1||m->measurement_ns>m->model_ns||(!m->quality&&m->measurement_ns>=m->model_ns)||!evg_encode_observation(o,p))return 0;p[5]=2;put64(p+148,m->model_ns);put64(p+156,m->measurement_ns);for(i=0;i<11;i++){if(!isfinite(m->value[i]))return 0;putdouble(p+164+8*i,m->value[i]);}p[147]=(unsigned char)m->quality;return 1;}
static int decode(const unsigned char *p,size_t n,evg_advisory_t *a,unsigned version){unsigned i;unsigned char h[32];evg_advisory_t x;if(!p||!a||n!=EVG_ADV_BYTES||memcmp(p,"EVG2\0",5)||p[5]!=version||p[6]!=0||p[7]!=2)return 0;hash(h);if(memcmp(h,p+32,32))return 0;for(i=73;i<80;i++)if(p[i])return 0;x.session=get64(p+8);x.seq=get64(p+16);x.source=get64(p+24);x.beta=getdouble(p+64);x.status=p[72];if(!x.session||!x.seq||!x.source||x.status<1||x.status>3||!isfinite(x.beta)||x.beta<0||x.beta>1)return 0;*a=x;return 1;}
int evg_decode_advisory(const unsigned char *p,size_t n,evg_advisory_t *a){return decode(p,n,a,1);}
void evg_link_init(evg_link_t *l,uint64_t session){memset(l,0,sizeof(*l));l->session=session;l->fd=-1;l->version=1;}
int evg_link_record(evg_link_t *l,const evg_observation_t *o){if(!l||!o||o->session!=l->session||!o->id||o->id<=l->last_source||!o->acquired||!isfinite(o->value[0])||o->quality)return 0;l->ring[o->id%EVG_LINK_RING]=(evg_source_t){o->id,o->acquired,o->value[0]};l->last_source=o->id;return 1;}
static int age(uint64_t now,uint64_t stamp){return stamp&&now>=stamp&&now-stamp<=EVG_LINK_TTL;}
int evg_link_accept(evg_link_t *l,const unsigned char *p,size_t n,uint64_t now){evg_advisory_t a;evg_source_t s;if(!l)return 0;++l->received;if(!decode(p,n,&a,l->version)||a.session!=l->session||a.seq<=l->high_seq||a.source<l->lease.source||(l->version==2&&a.source==l->lease.source))goto bad;s=l->ring[a.source%EVG_LINK_RING];if(s.id!=a.source||!age(now,s.acquired)||now<l->lease.receipt)goto bad;l->high_seq=a.seq;l->lease=(evg_lease_t){a.seq,a.source,s.acquired,now,s.demand,a.beta,a.status,l->version};++l->accepted;return 1;bad:++l->rejected;return 0;}
static int demand_valid(const evg_lease_t *l,double d){if(!isfinite(d)||!isfinite(l->demand))return 0;if(l->version!=2)return d==l->demand;if(fabs(d)<=5||fabs(l->demand)<=5)return fabs(d)<=5&&fabs(l->demand)<=5&&d*l->demand>=0;return d*l->demand>0&&fabs(d-l->demand)<=50+.05*fabs(l->demand);}
int evg_lease_fresh(const evg_lease_t *l,uint64_t now,double demand){return l&&l->status==EVG_PREF_VALID&&l->seq&&l->source&&l->receipt>=l->acquired&&age(now,l->receipt)&&age(now,l->acquired)&&demand_valid(l,demand);}
int evg_link_preference(const evg_link_t *l,uint64_t now,double demand,evg_split_preference_t *p,evg_lease_t *lease){*p=(evg_split_preference_t){EVG_PREF_ABSENT,.5};memset(lease,0,sizeof(*lease));if(!evg_lease_fresh(&l->lease,now,demand))return 0;*lease=l->lease;*p=(evg_split_preference_t){EVG_PREF_VALID,lease->beta};return 1;}
int evg_link_batch_preference(const evg_link_t *l,uint64_t now,double demand,
    uint64_t scheduled_release,uint64_t period,evg_split_preference_t *p,evg_lease_t *lease){
    uint64_t end;
    if(!p||!lease)return EVG_LINK_ABSENT;
    *p=(evg_split_preference_t){EVG_PREF_ABSENT,.5};
    memset(lease,0,sizeof(*lease));
    if(!l||!period||now<scheduled_release||UINT64_MAX-scheduled_release<period)
        return EVG_LINK_ABSENT;
    end=scheduled_release+period;
    if(now>=end||!evg_lease_fresh(&l->lease,now,demand))return EVG_LINK_ABSENT;
    if(!evg_lease_fresh(&l->lease,end,demand))return EVG_LINK_HORIZON_REJECT;
    *lease=l->lease;
    *p=(evg_split_preference_t){EVG_PREF_VALID,lease->beta};
    return EVG_LINK_SELECTED;
}
int evg_link_gate(const evg_lease_t *lease,int clock_ok,uint64_t now,double demand,evg_dispatch_result_t *auth){
    if(lease&&lease->seq&&(!clock_ok||!evg_lease_fresh(lease,now,demand))){auth->front_nm=0;auth->rear_nm=0;auth->flags|=EVG_AUTH_ADVICE;return 1;}return 0;
}
int evg_link_open(evg_link_t *l,const char *ip,unsigned port){struct sockaddr_in a;int fd,flags;if(!l||!l->session||!ip||!port||port>65535)return 0;memset(&a,0,sizeof(a));a.sin_family=AF_INET;a.sin_port=htons((uint16_t)port);if(inet_pton(AF_INET,ip,&a.sin_addr)!=1)return 0;fd=socket(AF_INET,SOCK_DGRAM,0);if(fd<0)return 0;flags=fcntl(fd,F_GETFL,0);if(flags<0||fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0||connect(fd,(struct sockaddr *)&a,sizeof(a))<0){close(fd);return 0;}l->fd=fd;return 1;}
void evg_link_close(evg_link_t *l){if(l->fd>=0)close(l->fd);l->fd=-1;}
void evg_link_send(evg_link_t *l,const evg_observation_t *o){unsigned char p[EVG_OBS_BYTES];if(l->fd<0||!evg_encode_observation(o,p)||send(l->fd,p,sizeof(p),0)!=(ssize_t)sizeof(p)||!evg_link_record(l,o)){++l->send_failed;return;}++l->sent;}
void evg_link_send_v2(evg_link_t *l,const evg_observation_t *o,const evg_measurement_t *m){unsigned char p[EVG_OBS_V2_BYTES];if(l->version!=2||l->fd<0||!evg_encode_observation_v2(o,m,p)||send(l->fd,p,sizeof(p),0)!=(ssize_t)sizeof(p)||!evg_link_record(l,o)){++l->send_failed;return;}++l->sent;}
void evg_link_poll(evg_link_t *l){unsigned i;unsigned char p[EVG_ADV_BYTES+1];for(i=0;i<EVG_LINK_RX_BUDGET;i++){struct timespec t;uint64_t now;ssize_t n=recv(l->fd,p,sizeof(p),0);if(n<0){if(errno!=EAGAIN&&errno!=EWOULDBLOCK)++l->rx_errors;return;}if(clock_gettime(CLOCK_MONOTONIC,&t)||t.tv_sec<0||t.tv_nsec<0||t.tv_nsec>=1000000000L||(uint64_t)t.tv_sec>UINT64_MAX/UINT64_C(1000000000)){++l->rx_errors;return;}now=(uint64_t)t.tv_sec*UINT64_C(1000000000);if(UINT64_MAX-now<(uint64_t)t.tv_nsec){++l->rx_errors;return;}now+=(uint64_t)t.tv_nsec;evg_link_accept(l,p,(size_t)n,now);}++l->budget_hits;}
