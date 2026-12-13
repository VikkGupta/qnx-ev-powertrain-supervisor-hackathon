#ifndef EVG_LINK_H
#define EVG_LINK_H
#include <stdint.h>
#include <stddef.h>
#include "evg_allocation.h"
#include "evg_dispatch.h"
#include "evg_measurement.h"
#define EVG_OBS_BYTES 148u
#define EVG_OBS_V2_BYTES 252u
#define EVG_ADV_BYTES 80u
#define EVG_LINK_TTL UINT64_C(100000000)
#define EVG_LINK_RING 16u
#define EVG_LINK_RX_BUDGET 8u
/* Explicit big-endian wire format; no native structure serialization. */
typedef struct {uint64_t session,id,acquired; double value[10]; uint32_t quality;} evg_observation_t;
typedef struct {uint64_t session,seq,source; double beta; unsigned status;} evg_advisory_t;
typedef struct {uint64_t id,acquired; double demand;} evg_source_t;
typedef struct {uint64_t seq,source,acquired,receipt; double demand,beta; unsigned status,version;} evg_lease_t;
typedef struct {
 uint64_t session,high_seq,last_source; evg_source_t ring[EVG_LINK_RING]; evg_lease_t lease;
 uint64_t sent,send_failed,received,accepted,rejected,rx_errors,budget_hits,valid_batches,expired_steps;
 int fd; unsigned version;
} evg_link_t;
int evg_encode_observation(const evg_observation_t *o,unsigned char *buf);
int evg_encode_observation_v2(const evg_observation_t *o,const evg_measurement_t *m,unsigned char *buf);
void evg_link_send_v2(evg_link_t *l,const evg_observation_t *o,const evg_measurement_t *m);
int evg_decode_advisory(const unsigned char *buf,size_t n,evg_advisory_t *a);
void evg_link_init(evg_link_t *l,uint64_t session);
int evg_link_record(evg_link_t *l,const evg_observation_t *o);
int evg_link_accept(evg_link_t *l,const unsigned char *buf,size_t n,uint64_t receipt);
int evg_lease_fresh(const evg_lease_t *lease,uint64_t now,double demand);
int evg_link_preference(const evg_link_t *l,uint64_t now,double demand,evg_split_preference_t *pref,evg_lease_t *lease);
/* Select only leases covering the entire scheduled slot. No renewal. */
enum { EVG_LINK_ABSENT=0, EVG_LINK_SELECTED=1, EVG_LINK_HORIZON_REJECT=2 };
int evg_link_batch_preference(const evg_link_t *l,uint64_t now,double demand,
    uint64_t scheduled_release,uint64_t period,evg_split_preference_t *pref,evg_lease_t *lease);
/* Restrictive gate on an immutable batch lease; does not alter original stop decision. */
int evg_link_gate(const evg_lease_t *lease,int clock_ok,uint64_t now,double demand,evg_dispatch_result_t *auth);
int evg_link_open(evg_link_t *l,const char *ip,unsigned port);
void evg_link_close(evg_link_t *l);
void evg_link_send(evg_link_t *l,const evg_observation_t *o);
void evg_link_poll(evg_link_t *l);
#endif
