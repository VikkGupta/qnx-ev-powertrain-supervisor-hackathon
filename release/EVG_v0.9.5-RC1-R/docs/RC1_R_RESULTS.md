# RC1-R implementation and verification record

**Disposition: host-verified functional correction; native QNX acceptance OPEN; timing repeatability OPEN.** Base: the 302-file RC1-IV package. No change to physical plant, allocator, Guardian implementation, timer service, scheduling policy, estimator, Python optimizer or wire encoding. The new lease predicate is invoked in the live C application for both v1 and v2. Reference/fast remains explicitly selectable (CLI reference default; target coordinator fast default). A3 is not part of this package.

## Requirements and implementation traceability

| ID | Change | Evidence / verdict |
|---|---|---|
| R01 | At decision, lease fresh now AND at next scheduled release (`evg_link_batch_preference`); no TTL extension, no renewal | `test_link_v2.c` boundary tests, 1,100-point independent age sweep, five compiled mutants detected; live T09 exercised two rejections |
| R02 | Near-expiry fallback through existing allocator and Guardian, no mid-batch authority increase | Archived T02 slot 401 reproduction with recorded timestamps, previous commands and speed, otherwise nominal initialized plant; 700 Nm feasible fallback; live T09 zero tracking error |
| R03 | Keep restrictive dispatch gate and deadline checks | T05 isolated host binary: 100 batches, 1,000 steps, slot 101 late, no committed substep in failed slot; normal runs stopping on deadlines retained |
| R04 | Distinguish predictable rejection, gate inhibition and attempted nonzero command after failed gate | appended batch fields and separate runtime lease summary; 9 Python audit tests; repaired known interleaved stderr summary parser |
| R05 | Process restart/dropout without bypassing sequence validation | actual separate-process Linux T01 and T02 pass; QNX remains pending |
| R06 | Isolated endurance and wake-test variants from same source | all three compiled; 600 s buffer capacity only in endurance; no target long-duration result yet |
| R07 | Preserve integrated estimator/optimizer and physical behavior | physical and intelligence source files unchanged, three new offline V3 runs matched archived RC1-IV observations/outcomes byte-for-byte; advisory content identical excluding compute time |

## Host tests

- 20 native GCC targets compiled (18 original + 2 variants).
- 13 C test executables passed. Link v2 extended from 21 to 52 assertions; runtime timer 24 mock checks; v0931 19,796 assertions; measurement 7 checks. 1,100 independently calculated age cases are covered by one assertion, not additional named tests.
- 183 existing Python tests and 9 new trace-auditor tests passed (192 total). Five separately compiled intentional C mutations failed tests as expected: omit horizon, use decision instead of horizon, wrong horizon origin, off-by-one horizon, leave nonzero expired command.
- Three new offline closed-loop runs: S01 24 s, S12 180 s, S13 600 s (804 s / 80,400 batches / 804,000 integration steps / 16,080 advisor decisions). All six physical CSVs byte-identical to matched RC1-IV V3. All advisory output records equal excluding compute time. This does not exercise UDP freshness.

## Actual Linux POSIX loopback results

These runs used the real runtime, separate Python processes, actual local UDP and actual monotonic time, under Linux SCHED_OTHER (not QNX HRT). T09 uses the synthetic fixed-beta fault peer, not the fast optimizer. All normal attempts are retained.

| Attempt | Requested | Completed batches | Verdict | Explanation |
|---|---:|---:|---|---|
| T05 | 5 s | 100 | PASS (expected exit 2) | actual injected late wake at slot 101, no committed step there |
| T01 | 24 s | 2,400 | PASS | 60 withheld replies; 297 fallback batches; 2,103 fully advised batches; no shortfall |
| T02 | 24 s | 2,400 | PASS | process killed at source 1001, fresh process first observed source 1216; 207 fallback batches; 2,193 fully advised batches; no shortfall |
| N24 attempt 1 | 24 s | 1,281 | FAIL | dispatch deadline stop after 12.819 s model time, partial batch retained |
| T09 | 24 s | 2,400 | PASS | 272 withheld packets; 2 horizon rejections; 1,085 fallback batches; no shortfall |
| N24 attempt 2 | 24 s | 2,390 | FAIL | 17.280 ms release lateness; stopped without catch-up |
| N24 attempt 3 | 24 s | 1,159 | FAIL | dispatch deadline stop; 11.590 s model time |

The three successful 24 s live fault experiments completed 7,200 batches and 72,000 plant steps. Zero committed lease-gate inhibitions, zero reported nonzero-after-failed-gate attempts, zero shortfall steps and no observed authority violations above 1e-8 Nm. The normal live runs are **not accepted**, regardless of faster advisor computation. Root cause of timing failures has not been determined. No hard-real-time guarantee. Do not claim that the lease fix resolves scheduling disturbances.

### New branch exercised in live T09

| Slot | Decision source age (ms) | Slot-end source age (ms) | Demand (Nm) | Max tracking error (Nm) |
|---|---:|---:|---:|---:|
| 1736 | 99.982497 | 109.873078 | 1,030 | 0 |
| 1761 | 99.991690 | 109.855829 | 980 | 0 |

At both slots the candidate was valid at decision, but could not cover the slot. The new trace shows selected sequence cleared, neutral preference, rejected source/receipt stamps retained and zero lease-gate inhibits. The whole-slot rule is conservative because actual dispatch can only occur strictly before slot end. Valid-at-horizon equality is permitted, and end arithmetic overflow rejected. The separate dispatch gate remains authoritative in unexpected failures. No claim of atomicity between sampled gate and actual physical actuation.

### Historical T02 failure

Recorded slot 401 source 391: acquisition 52918934564301 ns, receipt 52919004771009 ns, decision 52919034547649 ns, last gate 52919034636538 ns, scheduled release 52919033863160 ns. Source was 99.983348 ms old at decision and 100.072237 ms at last gate. A2 had 10 committed inhibited substeps with zero torque and 700 Nm tracking error, then recovery slew shortfall. RC1 component test uses these stamps and previous command/speed (nominal remaining state), not a full historical closed-loop trajectory replay. The archived T02 overall run failed due to a separate 12.312 ms late release; no QNX restart recovery was demonstrated in that run.

## Limitations and next gates

- Native QNX SDP compiler/VM unavailable in the build environment. Cross-build, verify target identity, HRT authorization, run native tests and deploy using the runbook. Do not substitute Linux measurements for QNX evidence.
- Normal live QNX, T01/T02/T09, remaining T04/T04d/T06/T07, repeatability and continuous endurance up to 600 s need execution/acceptance on target. Most individual target-specific variants are inherited/adapted from the A2 pack, not newly executed here.
- The 600 s capacity variant uses about 23.04 MB BSS on Linux (new trace fields included), not a native memory measurement. No continuous native endurance evidence yet.
- Audit observes recorded batch and gate timestamps and aggregate command invariants, not every actuator timestamp; no safety certification or production vehicle validation. Exact rejected packet attribution for all invalid packet variants is not guaranteed by aggregate packet counters.
- Windows RC1-IV replay speedup is inherited evidence (5.55x adaptation / 6.36x nominal). No new Windows benchmark for this C-only correction. No new physical efficiency opportunity claimed.
- Freeze RC1 only after native target tests satisfy their own acceptance gates. Preserve every failed attempt. Never weaken deadlines or lease to produce a passing demonstration.
