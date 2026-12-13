"""Separate Python process. No access to C command authority. Windows/Linux."""
import argparse, socket, time, json, math, sys
from protocol import decode_observation,encode_advisory,MODEL_HASH,decode_observation_v2,encode_advisory_v2
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.measurement_faults import SensorBoundary,CONFIG
from shared_model import optimize

def main():
    p=argparse.ArgumentParser();p.add_argument('--bind',default='127.0.0.1');p.add_argument('--port',type=int,default=49092);p.add_argument('--peer',default='127.0.0.1');p.add_argument('--session',type=int,required=True);p.add_argument('--grid',type=int,default=200);p.add_argument('--mode',choices=['jev','reference','adaptive'],default='jev');p.add_argument('--estimator',choices=['v094','v095-retain','v095-adaptive'],default='v094');p.add_argument('--log',required=True);p.add_argument('--duration-sec',type=float,default=0);p.add_argument('--drop-after',type=int,default=0,help='fault injection: drop replies after N responses');p.add_argument('--v2',action='store_true');p.add_argument('--fault',choices=CONFIG,default='M0');p.add_argument('--seed',type=int,default=94);p.add_argument('--recover-after',type=int,default=0,help='resume after this sequence');p.add_argument('--optimizer',choices=['reference','fast'],default='reference');a=p.parse_args()
    if a.mode=='adaptive' and not a.v2:p.error('adaptive requires --v2')
    if a.fault!='M0' and not a.v2:p.error('fault injection requires --v2')
    if a.recover_after and a.recover_after<=a.drop_after:p.error('recover-after must exceed drop-after')
    advisor=Supervisor(a.grid,a.estimator,a.optimizer);sensor=SensorBoundary(a.fault,a.seed)
    if not 0<a.session<2**64 or not 1<=a.grid<=1000 or not 1<=a.port<=65535 or a.duration_sec<0 or a.drop_after<0: p.error('invalid bounds')
    seq=0;count=0;last=0;endpoint=None;start=time.monotonic()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock,open(a.log,'x',encoding='utf-8') as log:
        sock.bind((a.bind,a.port));sock.settimeout(.1)
        print(f'LISTEN {a.bind}:{a.port} peer={a.peer} session={a.session} mode={a.mode} optimizer={a.optimizer} sha={MODEL_HASH.hex()}',flush=True)
        try:
            while not a.duration_sec or time.monotonic()-start<a.duration_sec:
                try:data,addr=sock.recvfrom(1024)
                except socket.timeout:continue
                if addr[0]!=a.peer or (endpoint is not None and addr!=endpoint):continue
                try:o=(decode_observation_v2 if a.v2 else decode_observation)(data)
                except ValueError:continue
                if o['session']!=a.session or o['source']<=last:continue
                endpoint=addr;last=o['source'];count+=1;seq=last if a.v2 else count
                t=time.perf_counter_ns();err=None;diag={};objective=None;observed=o
                try:
                    if a.mode=='adaptive':
                        observed=sensor.apply(o)
                        if observed is None:status,beta=3,.5;diag={'state':'missing'}
                        else:status,beta,diag=advisor.decide(observed)
                    elif a.mode=='jev':status,beta,objective=optimize(o,a.grid,optimizer=a.optimizer)
                    else:status,beta,objective=1,.35,None
                except Exception as exc:status,beta,objective=3,.5,None;err=repr(exc)
                elapsed=time.perf_counter_ns()-t
                if elapsed>100_000_000:status,beta=3,.5
                dropped=bool(a.drop_after and count>a.drop_after and (not a.recover_after or count<=a.recover_after))
                if not dropped:sock.sendto((encode_advisory_v2 if a.v2 else encode_advisory)(a.session,seq,last,beta,status),addr)
                visible={k:o[k] for k in ('session','source','stamp','model_ns')} if observed is None else {k:(None if isinstance(v,float) and not math.isfinite(v) else v) for k,v in observed.items()}
                log.write(json.dumps(dict(**visible,seq=seq,rx_count=count,status=status,beta=beta,chemical_w=objective,optimizer_ns=elapsed,optimizer=a.optimizer if a.mode!='reference' else 'not_used',integration_version='v0.9.5-RC1-IV',dropped=dropped,error=err,adaptive=diag),allow_nan=False)+'\n');log.flush()
        except KeyboardInterrupt:pass
    return 0
if __name__=='__main__':raise SystemExit(main())
