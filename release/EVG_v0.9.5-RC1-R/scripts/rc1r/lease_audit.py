"""Independent RC1 trace audit. Timestamp subtraction, not C predicates.
Checks sampled gate evidence, not atomic post-gate actuator timing.
"""
TTL=100_000_000
PERIOD=10_000_000

def audit_lease(batches,timing,counters,advisors=None,completed=True):
    errors=[]; horizons=0; inhibits=0; selected=0; full=0; max_age=0
    def check(ok,msg):
        if not ok: errors.append(msg)
    tmap={int(t['slot']):t for t in timing}
    check(len(tmap)==len(timing),'duplicate timing slot')
    if not batches: errors.append('no batch evidence')
    for r in batches:
        slot=int(r['slot']);p=f'slot {slot}: ';t=tmap.get(slot)
        if t is None:errors.append(p+'missing timing row');continue
        required=('horizon_reject','rejected_seq','rejected_source','rejected_acquired_ns','rejected_receipt_ns')
        if any(k not in r for k in required):errors.append(p+'RC1 lease trace schema missing');continue
        seq,src,ac,rec,dec,steps,advised,expired,last=(int(r[k]) for k in ('seq','source','acquired_ns','receipt_ns','decision_ns','steps','advised_steps','expired_steps','last_dispatch_ns'))
        h,rs,ro,ra,rr=(int(r[k]) for k in required)
        release=int(t['deadline_ns']);end=release+PERIOD
        check(h in (0,1),p+'horizon flag')
        check(0<=advised<=steps<=10 and 0<=expired<=steps and advised+expired<=steps,p+'counters')
        inhibits+=expired; horizons+=h
        if seq:
            selected+=1;full+=int(advised==10)
            check(src>0 and not h and 0<ac<=rec<=dec and release<=dec<end,p+'selected lease chronology')
            check(0<=end-ac<=TTL and 0<=end-rec<=TTL,p+'selected lease cannot cover full slot')
            if advised:
                check(dec<=last<end and last-ac<=TTL and last-rec<=TTL,p+'sampled dispatch age/deadline');max_age=max(max_age,last-ac)
            if advisors is not None:
                o=advisors.get(src);check(o is not None and o['seq']==seq and o['stamp']==ac,p+'selected source not matched to valid advisor')
        else:
            check(not(src or ac or rec or advised or expired),p+'absent lease has nonzero selected fields')
        if h:
            check(not seq and rs>0 and ro>0 and 0<ra<=rr<=dec and release<=dec<end,p+'rejection chronology')
            check(0<=dec-ra<=TTL and 0<=dec-rr<=TTL and (end-ra>TTL or end-rr>TTL),p+'rejection not fresh-now/expired-at-horizon')
            check(float(r['beta'])==.5,p+'fallback preference not neutral')
            if advisors is not None:
                o=advisors.get(ro);check(o is not None and o['seq']==rs and o['stamp']==ra,p+'rejected source not matched to valid advisor')
                if o is not None:
                    d,sd=float(r['demand_nm']),float(o['demand'])
                    compatible=(abs(d)<=5 and abs(sd)<=5 and d*sd>=0) if abs(d)<=5 or abs(sd)<=5 else d*sd>0 and abs(d-sd)<=50+.05*abs(sd)+1e-10
                    check(compatible,p+'horizon rejection demand not compatible')
        else:check(not(rs or ro or ra or rr),p+'non-rejected row contains rejected lease')
    check(counters.get('horizon_rejects')==horizons,'horizon rejection count mismatch')
    check(counters.get('lease_nonzero_attempts')==0,'nonzero command after failed lease gate or missing counter')
    # Gate invocations may include a noncommitted step on failed/partial runs.
    if completed:check(counters.get('lease_gate_inhibits')==inhibits,'gate inhibit count mismatch')
    else:check(counters.get('lease_gate_inhibits',-1)>=inhibits,'gate inhibit count below committed prefix')
    check(counters.get('lease_gate_inhibits')==0,'lease-gate inhibition observed; full-slot continuity gate failed')
    return dict(pass_=not errors,failures=len(errors),first_errors=errors[:30],horizon_rejects=horizons,committed_lease_inhibits=inhibits,selected_batches=selected,full_advised_batches=full,max_sampled_source_age_ms=max_age/1e6)
