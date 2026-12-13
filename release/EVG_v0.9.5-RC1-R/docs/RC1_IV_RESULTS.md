# RC1-IV verification results — 2026-12-11

**Status: host integration verified; target acceptance pending.** No C or QNX binary change. Reference default retained. RC1-R expiry defect and QNX deadline/restart issues remain open.

- A2 source manifest: 279/279; B1/B2 supplied SHA manifests passed.
- 18 host targets built; 13 C executables passed. 168 existing Python tests + 15 new routing/wire tests passed (183 total). Actual UDP loopback only, not QNX.
- Independent optimizer comparison: 2,143 recorded, 1,200 random seed 99501, 11 explicit boundary cases; four invalid input pairs; no full-result differences; zero objective difference. 366 infeasible valid-input cases, 2,988 feasible. Independent selected-candidate torque/power checks passed. Reference is a comparator, not a proof of global physical optimality.
- 36/36 closed-loop runs, 18/18 matched pairs, 441,600 batches, 4,416,000 steps, 88,320 decisions; 44,160 reference/fast decision comparisons (all fields except compute time and optimizer label equal). All 36 paired observation/outcome files byte-identical; 20 archived A2 CSV files reproduced. Independent physical balance/authority audit passed. One injected beta mutation detected. S12/S13/S06 have matching physical shortfalls, not zero shortfall.
- B2: 16,800 causal replay checks; predictor unchanged, no predictive actuation claim.

## Linux full supervisor replay (three alternating paired repetitions)

| Profile | Optimizer | Mean ms | P99 ms | Max ms | >=50 ms |
|---|---|---:|---:|---:|---:|
| qnx_v095a2_hrt_adaptation_001.jsonl | reference | 4.905 | 7.500 | 11.956 | 0 |
| qnx_v095a2_hrt_adaptation_001.jsonl | fast | 0.932 | 2.104 | 90.022 | 1 |
| qnx_v095a2_hrt_60s_001.jsonl | reference | 2.904 | 5.631 | 20.328 | 0 |
| qnx_v095a2_hrt_60s_001.jsonl | fast | 0.455 | 1.189 | 7.473 | 0 |

8,400 repeated replay output comparisons matched. Linux wall-clock timing under uncontrolled host conditions, including some overlap with evidence audit; excludes transport/logging. One fast sample 90.022 ms: cannot claim WCET or always meeting 50 ms. Windows and live QNX gates pending. No new energy savings attributable to faster implementation.

See campaign_audit.json, archive_parity.json, optimizer_audit.json, benchmark and logs for detailed evidence.
