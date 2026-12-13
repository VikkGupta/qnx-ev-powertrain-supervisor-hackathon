# v0.9.4 verification and release gates

**Disposition: host-verified development candidate, NOT final release acceptance.** No QNX SDK or target VM is available in this build environment. The source compiles on Linux GCC, not cross-compiled here. Host timing is not QNX timing or hard-real-time proof. All acceptance targets taken from the requested scope before evaluation; no target changed to fit results. The supplied 25 offline runs and 3 final live host runs are synthetic experiments, not field validation. Source-based sequencing was added after the initial live test to permit real HPC restart; earlier development evidence (including one host deadline miss) is retained separately.

## Gate assessment

| Gate | Status | Evidence / qualification |
|---|---|---|
| G94-01 | PASS (host) | 14/14 byte-identical CSV files, seven original nominal journeys; 12 C test executables pass; protected core and Person B unchanged. |
| G94-02 | PASS (interface/code review) | Public DTO and pipe/UDP contain no true coefficients/profile ID/future demand. Simulation evaluator retains truth; not adversarial process isolation. |
| G94-03 | PASS (component) | Both-axle synthetic step and ramp identification tests within 0.01 after convergence; actual S01 rear step demonstrated. Long-journey identification limited. |
| G94-04 | PASS (tested cases) | M1–M11 end-to-end fault runs; bounded estimates and sampled authority, seeded reproducibility. No exhaustive stress sweep. |
| G94-05 | PASS (tested cases) | Low torque immediately disables adaptive influence; info decays through missing intervals. Overly conservative for long journeys. |
| G94-06 | PARTIAL / KPI FAIL | Matched-performance improvement on all three primary cases. S01 88.68% recovery; S12 15.92%; S13 51.16%. Long cases miss 80% target. |
| G94-07 | PASS (S01 U0) | 0.00000576% energy penalty vs 0.05% maximum; other U0 adaptive journeys not tested. |
| G94-08 | PASS (host component) | v1 retained; v2 golden vector, boundary tests, malformed/stale/replay checks; 7 v1 and 6 v2 link mutants detected. No authenticated-network claim. |
| G94-09 | OPEN | Dynamic UDP v2 Linux runtime passes; actual QNX execution and timing not performed. |
| G94-10 | PASS (host) / QNX OPEN | 30 dropped replies and actual HPC process kill/restart; independent local fallback and resumed advice; no expired dispatch observed. |
| G94-11 | PASS (offline) | Causal trend and persistence metrics at all five horizons; rolling empirical interval coverage evaluated without future leakage. No predictive optimization. |
| G94-12 | PASS (delivered evidence) | Independent audit of recorded CSV/JSONL, raw data in separate evidence ZIP, manifests and reproducible scripts. |

## Primary performance table

All rows use the same nominal deterministic EVG reference and same-rate oracle20 (20 Hz; knows physical coefficients only for evaluator comparison). Raw energy difference is interpreted as saving only if wheel torque, speed, distance, wheel work and cumulative shortfall match the baseline within specified tolerances.

| Scenario | Nominal Wh | Adaptive Wh | Oracle20 Wh | Recovery | Target |
|---|---:|---:|---:|---:|---|
| S01-U3 M0 | 590.222785 | 588.917348 | 588.750669 | 88.68% | ≥80% PASS |
| S01-U3 M2 (100 W, seed 731) | 590.222785 | 588.904694 | 588.750669 | 89.54% | ≥50% PASS (one seed) |
| S12-U3 M0 | 961.359532 | 961.206745 | 960.399522 | 15.92% | ≥80% FAIL |
| S13-U5 M0 | 2745.906773 | 2745.003838 | 2744.141843 | 51.16% | ≥80% FAIL |

All primary comparisons mechanically matched. Energy savings are small in total Wh; recovery metric measures the available reference opportunity, not overall range improvement. S01 fixed 50:50 and nominal numerical JEV included; longer cases include nominal, adaptive and oracle20 only. M4 bias, M8 delay and M11 combined disturbance abstain from adaptation, returning nominal JEV (slight 0.00272% energy penalty vs deterministic nominal). M7 freeze degrades recovery to 27.48%. One 100 W holdout seed is not statistical validation. Detailed fault, error and confidence metrics in `audit.json`.

## Host live final adapter

| Experiment | Batches | Valid advice batches | Fallback batches | Expired steps | Runtime exit |
|---|---:|---:|---:|---:|---:|
| No injected link fault, dynamic S01-U3 | 1400 | 1394 (99.57%) | 6 | 0 | 0 |
| 30 dropped responses | 1400 | 1253 (89.50%) | 147 | 0 | 0 |
| Actual HPC process kill/restart | 1400 | 1193 (85.21%) | 207 | 0 | 0 |

All final runs completed 14 s with no observed missed release slots and zero authority excess beyond numerical tolerance. One earlier development run missed a scheduling deadline; evidence retained. Actual restart included 201 fallback batches after lease TTL and before the recorded readiness marker, then accepted new advice. No claim that host scheduling is deterministic or that worst-case optimizer time meets 10 ms (one 90.34 ms observation). QNX strict deadline and cross-build gates open. Runtime batch traces are sampled; source/receipt lifetime and final dispatch time independently checked. Per-substep gate has component/mutation checks, not full hardware trace instrumentation.

## R94 traceability

| Requirement | Implementation | Evidence |
|---|---|---|
| R94-01 | `evg_measurement.c`, `OBS94`, `protocol.py` v2 | measurement C test, golden vector, sampled chronology |
| R94-02 | `measurement_faults.py`, JSON profiles | M1–M11, determinism unit test |
| R94-03 | `estimator.py` | step/ramp and noise tests, advisor logs |
| R94-04 | estimator info, sigma, supervisor q | low excitation test, audit confidence and parameter RMSE |
| R94-05 | `shared_model.py` optional coefficients, supervisor | analytical optimum test, matched performance matrix |
| R94-06 | robust residual confirmation, bus monitor | isolated/sustained residual handling, M4/M7 evidence |
| R94-07 | nominal preference / explicit unavailable | bias/delay tests, U0 and fault matrix |
| R94-08 | `run_v094.py`, `run_campaign_v094.py`, `check_v094.py` | 25 audited runs, same-cadence oracle |
| R94-09 | opt-in C live v2 and Python adapter | host dynamic live; QNX open |
| R94-10 | `predictor.py` | persistence/trend forecast metrics and causal interval evaluation |
| R94-11 (P1) | deferred | no perfect-preview experiment or predictive optimizer |
| R94-12 (P1) | deferred | no jointly estimated bias state |
| R94-13 | v2 source-based sequence, local lease fallback | host drop/recovery and process kill/restart; QNX open |

## Reproduction

Use `python scripts/verify_v094.py` for functional gates; `python scripts/run_campaign_v094.py build/recheck094` for offline runs; `python scripts/check_v094.py build/recheck094 --report build/recheck094/audit.json` for raw evidence audit. Run baseline replay with original nominal evidence ZIP via `scripts/check_baseline_v094.py`. Live smoke and restart scripts are Linux diagnostic tests. QNX cross-build and run steps in QNX_RUNBOOK_v094.md. Do not edit historical evidence; use fresh output directories. Raw traces contain evaluator-only simulated measurements and JEV-visible logs in separate files. The manifest checks delivered files, not semantic correctness.
