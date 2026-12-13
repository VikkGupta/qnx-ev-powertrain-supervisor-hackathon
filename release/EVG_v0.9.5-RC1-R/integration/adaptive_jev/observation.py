"""Explicit public DTO. Measurement time refers to pre-integration diagnostics."""
import math
CURRENT = ('demand','vx','wf','wr','soc','temp','mu','grade','pf','pr')
MEASURED = ('tf','tr','mf','mr','df','dr','terminal','current','voltage')
ENVELOPE = ('discharge','charge')
FIELDS = CURRENT + MEASURED + ENVELOPE

def from_pipe(line):
    tag,*v=line.split()
    if tag!='OBS94' or len(v)!=25: raise ValueError('pipe schema')
    source,model_ns,measurement_ns,quality=map(int,v[:4])
    return dict(zip(FIELDS,map(float,v[4:])),source=source,model_ns=model_ns,
                measurement_ns=measurement_ns,quality=quality,stamp=model_ns+1,session=1)

def valid_current(o):
    return (all(math.isfinite(o[k]) for k in CURRENT+ENVELOPE) and
            .5<=o['vx']<=80 and 0<=o['wf']<=1700 and 0<=o['wr']<=1700 and
            .05<=o['soc']<=.95 and -40<=o['temp']<=120 and .05<=o['mu']<=1.5 and
            abs(o['grade'])<=.15 and o['discharge']>=0 and o['charge']>=0)

def valid_measurement(o, max_age):
    return (o['quality']==0 and 0<=o['measurement_ns']<o['model_ns'] and
            o['model_ns']-o['measurement_ns']<=max_age and
            all(math.isfinite(o[k]) for k in MEASURED) and
            abs(o['tf'])<=201 and abs(o['tr'])<=201 and
            0<=o['mf']<=1700 and 0<=o['mr']<=1700 and
            abs(o['df'])<=300000 and abs(o['dr'])<=300000 and
            o['voltage']>0 and abs(o['terminal']-o['current']*o['voltage'])<1.)
