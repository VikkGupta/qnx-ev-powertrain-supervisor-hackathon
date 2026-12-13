"""EVG2 protocol v1. Network byte order; all times belong to QNX clock."""
import struct, math, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MODEL_BYTES = (ROOT / 'config/model.json').read_bytes()
MODEL_HASH = hashlib.sha256(MODEL_BYTES).digest()
OBS = struct.Struct('!4sHHQQQ32s10dI')
ADV = struct.Struct('!4sHHQQQ32sdB7x')

def decode_observation(data):
    if len(data) != OBS.size: raise ValueError('observation size')
    magic, version, kind, session, source, stamp, h, *v = OBS.unpack(data)
    if (magic,version,kind,h)!=(b'EVG2',1,1,MODEL_HASH) or not all((session,source,stamp)) or v[-1]!=0 or not all(map(math.isfinite,v[:-1])): raise ValueError('observation header or quality')
    demand,vx,wf,wr,soc,temp,mu,grade,pf,pr,_=v
    if not (.5<=vx<=80 and 0<=wf and 0<=wr and .05<=soc<=.95 and -40<=temp<=120 and .05<=mu<=1.5 and abs(grade)<=.15): raise ValueError('observation domain')
    return dict(session=session,source=source,stamp=stamp,demand=demand,vx=vx,wf=wf,wr=wr,soc=soc,temp=temp,mu=mu,grade=grade,pf=pf,pr=pr)

def encode_advisory(session, seq, source, beta, status):
    if not all((session,seq,source)) or status not in (1,2,3) or not math.isfinite(beta) or not 0<=beta<=1: raise ValueError('advisory field')
    return ADV.pack(b'EVG2',1,2,session,seq,source,MODEL_HASH,beta,status)

# v2 extends the existing prefix: quality now describes measurement validity.
OBS_V2 = struct.Struct('!4sHHQQQ32s10dIQQ11d')
def decode_observation_v2(data):
    from adaptive_jev.observation import CURRENT,MEASURED,ENVELOPE,valid_current
    if len(data)!=OBS_V2.size:raise ValueError('v2 observation size')
    magic,version,kind,session,source,stamp,h,*v=OBS_V2.unpack(data)
    if (magic,version,kind,h)!=(b'EVG2',2,1,MODEL_HASH) or not all((session,source,stamp)):raise ValueError('v2 header')
    quality,model_ns,measurement_ns=v[10:13]
    if quality not in (0,1) or measurement_ns>model_ns or (quality==0 and measurement_ns>=model_ns):raise ValueError('v2 chronology')
    o=dict(zip(CURRENT+MEASURED+ENVELOPE,v[:10]+v[13:]),session=session,source=source,stamp=stamp,quality=quality,model_ns=model_ns,measurement_ns=measurement_ns)
    if not valid_current(o) or not all(math.isfinite(o[k]) for k in MEASURED):raise ValueError('v2 domain')
    return o

def encode_advisory_v2(session,seq,source,beta,status):
    p=bytearray(encode_advisory(session,seq,source,beta,status));p[5]=2;return bytes(p)
