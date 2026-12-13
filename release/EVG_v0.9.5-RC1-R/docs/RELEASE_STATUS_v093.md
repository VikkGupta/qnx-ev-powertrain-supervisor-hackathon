# v0.9.3 release status and traceability

Release label: **host-verified candidate; QNX target acceptance pending**. The baseline v0.9.2 archive verified 288/288 files before modification. Nominal model SHA unchanged. Existing Person B source and protocol unchanged. Original package manifest retained under baseline/. Historical evidence outside evidence/v093 is not new release evidence.

| Requirement | Implementation | Evidence/status |
|---|---|---|
| R93-01 separate actual/nominal | `evg_plant_step_actual`, `evg_energy_step_actual`, controller view | legacy tests and nominal regression; host pass |
| R93-02 bounded uncertainty | `evg_scenario.c`, public bounds config, U1–U4 | component tests, independent 120-state/2040-point audit; host pass |
| R93-03 individual electrical measurements | offline 20 Hz coherent measurement CSV | independent reconstructed motor/DC power; host pass |
| R93-04 dynamic drive | six 24-second profiles, C runner, optional scheduled drive | 32 completed offline runs; host pass |
| R93-05 power availability | current battery discharge/charge envelope columns | host pass; no separate wheel availability optimization output |
| R93-06 energy | front/rear cumulative loss, all other energy boundaries | 76,800 batch rows audited; max residual 1.68e-8 J |
| R93-07 Person B pilot | data/predictive_pilot | 2,880 nominal observations, 14,400 outcome rows |
| R93-08 benchmarks | fixed/nominal/instantaneous true-a reference/Python JEV | 22 matched comparisons; host pass |
| R93-09 measurement interface | explicit CSV contract; previous committed sample | offline ready; wire extension and scheduled export deferred |
| R93-10 thermal | none | deferred |
| R93-11 battery uncertainty | none | deferred |

## Evidence summary

- 13 Linux GCC executables compiled with C99, warnings as errors; 401 inherited + 171 new component assertions passed. UDP protocol Python tests and 144 C/Python operating-point parity checks passed.
- 32 offline runs, 768,000 committed 1 ms steps, 76,800 batch outcome rows, 15,360 observations. 22 mechanically matched comparisons; maximum sampled speed delta 7.11e-15 m/s and cumulative wheel work delta 2.33e-10 J. CSV audit zero discrepancies; all 64 trace CSVs reproduced byte-for-byte on rerun. Negative-control CSV corruption rejected (4 discrepancies). Per-step internal checks not equivalent to independent per-step raw trace verification.
- Scheduled host U3 smoke 12 s initial pass and final isolated pass, 1,200 batches, 12,000 steps, 226.186182636 Wh, no observed missed release or overrun. Final isolated maximum elapsed batch time 1097.578 us. A concurrent smoke during reproducibility campaign stopped at 2,270 committed steps, exit 2, one release deadline miss; retained as `host_dynamic_final.*`. Concurrency coincided with the miss; cause not isolated. Linux SCHED_OTHER host, not QNX timing. No full v093 live UDP timing regression performed here (existing component and protocol tests rerun, offline JEV grid executed).
- Original four-second allocation regression matched nominal results: fixed 33.193615130980206 Wh, optimized 33.12385755323959 Wh, 0.2101536% reduction with equal wheel work. Not new adaptive benefit.
- QNX SDK and VM absent. Cross-build and smoke runbook supplied; target G93-11 pending. No claim that QNX build or target execution succeeded.

## Important engineering result

S01 U3 (24 s; actual rear coefficient step .065 to .18 at 8 s): fixed 589.072768 Wh, nominal analytical 590.222785 Wh, nominal Python JEV 590.238841 Wh, ideal instantaneous true-coefficient reference 588.750669 Wh. Same wheel work 1,823,454.5775 J, same distance 651.872485 m. Available gain vs nominal 1.472116 Wh / 0.249417%; gain vs fixed only 0.322099 Wh / 0.05468%. Strong synthetic disturbance; not evidence of real-world range improvement. U1/U2/U4 included; see JSON. Exact noiseless measurements make estimation easier; add measurement noise and independent holdout disturbance cases in v094. Do not spend remaining time inventing larger degradation to inflate gain. The adaptive estimator should recover a defined fraction of reference opportunity and not harm nominal behavior.

## Outstanding

No adaptive JEV or future-demand optimizer, no live dynamic advice, no new wire format, no sensor noise U5, no individual motor thermal states, no battery uncertainty or full binding battery-limited trajectory. Fixed conservative margins may reject otherwise feasible points near tight battery envelopes; explicitly fail closed. Runtime dynamic mode currently supports fixed/optimized only. Dynamic QNX batch log uses inherited schema; expanded measurement export is offline. No production qualification required for hackathon.
