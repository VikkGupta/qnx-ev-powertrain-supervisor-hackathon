"""Independent checks of the teaching supervisor CSV; no controller code imported."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

FIELDS = 'slot,release_ns,wake_ns,decision_ns,gate_ns,receipt_ns,valid,invalid,advice,share,demand,limit,front,rear,committed,state,counter_ticks'.split(',')
PERIOD = 10_000_000
LEASE = 100_000_000

def require(condition, message):
    if not condition:
        raise ValueError(message)

def audit(path, cycles, limit=100, late_slot=None, recovery=False):
    require(1 <= cycles <= 6000 and 0 <= limit <= 100, 'invalid test requirements')
    require(late_slot is None or 1 <= late_slot <= cycles, 'invalid injected slot')
    require(not (late_slot and recovery), 'choose a single exercise')
    with Path(path).open(newline='', encoding='ascii') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == FIELDS, 'schema mismatch')
        rows = list(reader)
    expected_rows = late_slot or cycles
    require(len(rows) == expected_rows, f'expected {expected_rows} rows, got {len(rows)}')
    start = None
    old_receipt, old_advice = 0, -1
    last_gate = 0
    max_response = 0
    advised, fallback, rejected = 0, 0, 0
    phase = 0
    for i, raw in enumerate(rows, 1):
        require(None not in raw and all(v is not None for v in raw.values()), f'row {i}: invalid CSV width')
        r = {k: (v if k == 'state' else int(v)) for k,v in raw.items()}
        def ck(condition, message): require(condition, f'row {i}: {message}')
        ck(r['slot'] == i, 'slot sequence')
        if start is None: start = r['release_ns']
        release, wake, decision, gate, receipt = (r[k] for k in ('release_ns','wake_ns','decision_ns','gate_ns','receipt_ns'))
        ck(release > 0 and release == start + (i-1)*PERIOD, 'absolute schedule')
        ck(last_gate <= wake and release <= wake <= gate, 'timestamp ordering')
        ck(r['demand'] == 80 and r['limit'] == limit, 'test demand/limit changed')
        ck(0 <= r['valid'] <= 8 and 0 <= r['invalid'] <= 8 and r['valid']+r['invalid'] <= 8, 'receive budget')
        ck(r['counter_ticks'] >= 0, 'counter')
        last_gate = gate
        rejected += r['invalid']
        if late_slot == i:
            ck(r['state'] == 'STOP_WAKE' and r['committed'] == 0 and wake-release >= 2*PERIOD, 'expected injected late wake')
            ck(decision == receipt == r['valid'] == r['invalid'] == r['counter_ticks'] == 0 and gate == wake, 'late wake did work')
            ck(all(r[k] == -1 for k in ('advice','share','front','rear')), 'uncommitted output')
            continue
        ck(r['committed'] == 1 and r['state'] in ('ADVISED','FALLBACK'), 'unexpected stop')
        ck(wake <= decision <= gate < release+PERIOD, 'deadline or decision ordering')
        if r['valid']:
            ck(max(wake,old_receipt) <= receipt <= decision and 0 <= r['advice'] <= 100, 'valid advice receipt')
        else:
            ck((receipt,r['advice']) == (old_receipt,old_advice), 'lease/advice changed without valid packet')
        old_receipt,old_advice = receipt,r['advice']
        fresh = receipt > 0 and decision-receipt < LEASE
        expected_share = r['advice'] if fresh else 50
        ck(r['state'] == ('ADVISED' if fresh else 'FALLBACK') and r['share'] == expected_share, 'freshness or fallback')
        # Independent arithmetic constraints: bounded sum and integer split inequality.
        total = min(80, limit)
        ck(0 <= r['front'] <= total and 0 <= r['rear'] <= total and r['front']+r['rear'] == total, 'torque bounds/sum')
        ck(100*r['front'] <= total*expected_share < 100*(r['front']+1), 'integer torque split')
        max_response = max(max_response, gate-release)
        advised += fresh; fallback += not fresh
        # Observe ordered 75% advice -> expiry -> invalid traffic during fallback -> 25% advice.
        if phase == 0 and fresh and r['share'] == 75: phase = 1
        elif phase == 1 and not fresh: phase = 2
        if phase == 2 and not fresh and r['invalid'] > 0: phase = 3
        elif phase == 3 and fresh and r['share'] == 25: phase = 4
    if recovery:
        require(phase == 4, 'missing ordered valid -> fallback -> invalid -> recovered sequence')
    return {'rows': len(rows), 'committed': advised+fallback, 'advised': advised, 'fallback': fallback,
            'invalid_packets': rejected, 'maximum_committed_gate_response_ms': max_response/1e6,
            'expected_stop_slot': late_slot, 'recovery_sequence_observed': phase == 4,
            'sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest()}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv', type=Path)
    p.add_argument('--cycles', type=int, required=True)
    p.add_argument('--limit', type=int, default=100)
    p.add_argument('--late-slot', type=int)
    p.add_argument('--recovery', action='store_true')
    a = p.parse_args()
    try: result = audit(a.csv,a.cycles,a.limit,a.late_slot,a.recovery)
    except (ValueError,OSError) as exc:
        p.exit(1,f'AUDIT FAIL: {exc}\n')
    print(json.dumps(result,indent=2)); print('AUDIT PASS (selected trace checks; not safety certification)')

if __name__ == '__main__': main()
