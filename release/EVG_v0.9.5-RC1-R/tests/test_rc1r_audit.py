"""Independent trace-audit fault injections; do not generate expected from C."""
import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/rc1r'))
from lease_audit import audit_lease
from target_tests import summary

def fixture():
    release=1_095_000_000;decision=1_099_983_000
    b=dict(slot=401,seq=0,source=0,acquired_ns=0,receipt_ns=0,decision_ns=decision,steps=10,advised_steps=0,expired_steps=0,last_dispatch_ns=1_100_072_000,beta=.5,demand_nm=700,horizon_reject=1,rejected_seq=391,rejected_source=391,rejected_acquired_ns=1_000_000_000,rejected_receipt_ns=1_070_000_000)
    t=dict(slot=401,deadline_ns=release);c=dict(horizon_rejects=1,lease_gate_inhibits=0,lease_nonzero_attempts=0);a={391:dict(seq=391,stamp=1_000_000_000,demand=690)}
    return [b],[t],c,a

def test_fallback_fixture():assert audit_lease(*fixture())['pass_']
def test_horizon_bypass_detected():
    b,t,c,a=fixture();x=b[0];x.update(seq=391,source=391,acquired_ns=1_000_000_000,receipt_ns=1_070_000_000,advised_steps=10,horizon_reject=0,rejected_seq=0,rejected_source=0,rejected_acquired_ns=0,rejected_receipt_ns=0,beta=.35);c['horizon_rejects']=0
    assert not audit_lease(b,t,c,a)['pass_']
def test_early_rejection_detected():
    b,t,c,a=fixture();b[0]['rejected_acquired_ns']=1_006_000_000;a[391]['stamp']=1_006_000_000
    assert not audit_lease(b,t,c,a)['pass_']
def test_nonzero_inhibited_attempt_detected():
    b,t,c,a=fixture();c['lease_nonzero_attempts']=1
    assert not audit_lease(b,t,c,a)['pass_']
def test_rejected_timestamp_future_detected():
    b,t,c,a=fixture();b[0]['rejected_receipt_ns']=b[0]['decision_ns']+1
    assert not audit_lease(b,t,c,a)['pass_']
def test_missing_schema_detected():
    b,t,c,a=fixture();del b[0]['horizon_reject']
    assert not audit_lease(b,t,c,a)['pass_']
def test_counter_disagreement_detected():
    b,t,c,a=fixture();c['horizon_rejects']=0
    assert not audit_lease(b,t,c,a)['pass_']
def test_incompatible_demand_detected():
    b,t,c,a=fixture();a[391]['demand']=-690
    assert not audit_lease(b,t,c,a)['pass_']
def test_legacy_interleaved_stderr():
    text='Allocation summary: mode=3 max_shortfall_nmRUNTIME BENCHMARK NOT PASSED: completed 1045 batches and accounted for 1045 / 2400 release slots.\n=700 max_authority_excess_nm=2.27373675443e-13\n'
    assert summary(text,'Allocation summary:')['max_authority_excess_nm']==2.27373675443e-13
    assert summary(text,'Allocation summary:')['max_shortfall_nm']==700
