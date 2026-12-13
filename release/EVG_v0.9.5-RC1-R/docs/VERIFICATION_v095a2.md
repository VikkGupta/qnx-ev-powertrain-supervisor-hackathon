# v0.9.5-A2 — hackathon estimator candidate

## Decision
E2 (`v095-adaptive`) is preferred for the next integration test; E0 (`v094`) remains the CLI default. E1 (`v095-retain`) is retained for ablation, not promoted. No runtime, plant, model hash, Guardian, protocol or Person B optimizer changes. A2 retains the A1 C sources, including unresolved wake-delay injection regression; the deployed v0.9.4 C binary is the fallback. No QNX live A2 execution has been performed. A1 HRT non-live feasibility was demonstrated on the target, but comparative promotion and live HRT are open.

## Method
Frozen candidate settings: 25 Nm informative threshold, 15 s heuristic retention half-life. Valid low-excitation observations retain last accepted estimate and decay trust with model elapsed time. Invalid observations suppress and clear retained trust; existing bus and chronology checks and RLS change confirmation remain. At informative torque, the original RLS update is used. Gaps age information and reset consecutive-change confirmation. E2 optimizes using independently weighted effective loss coefficients; its legacy `q` field is max axle weight, not global beta blend or calibrated confidence. Inspect `axle_weights`, `effective_coefficients`, `front`, `rear`, `seconds_since_informative`, `excitation`, `retained_q` and `measurement_trusted`. The existing forecast, bus checks, and optimizer remain unchanged. The estimator has no simulator coefficient or future-data inputs. The evaluation uses synthetic truth only in the C simulator and independent auditor.

## New evidence
45/45 completed offline closed-loop runs, 6,408,000 plant substeps, 66,240 advisor decisions, 200 grid intervals for all runs. Audit verifies chronological counts, finite values, torque sign/bounds, energy balance, measurement equations, mechanical equivalence and E2 coefficient algebra. Four E0 energy results exactly reproduce archived baseline values. Maximum observed wheel authority excess 4.55e-13 Nm (roundoff). All 13 host C test executables and original eight Python tests passed; nine A2 tests and three targeted mutation checks passed. Host live E2 UDP v2: 2400 batches, 480 accepted messages, 2399 advised batches, one fallback, zero expired steps and zero independent link/timing audit failures. No claim of QNX timing or network latency from these host runs. Offline campaign was concurrent, so compute timings are not performance-promotion evidence.

| Scenario | E0 recovery | E1 recovery | E2 recovery | E2 saving vs nominal Wh | E2 saving vs fixed Wh |
|---|---:|---:|---:|---:|---:|
| S01-U3 | 88.68% | 88.68% | 89.25% | 1.314 | .164 |
| S12-U3 | 15.92% | -1.09% | 75.42% | .724 | .050 |
| S13-U5 | 51.16% | 41.48% | 66.85% | 1.180 | .142 |
| S12-U4 designated holdout | 11.30% | -1.16% | 65.51% | .276 | .116 |

S01-U0 nominal penalty 0.00000576%; one 100 W noise seed (731), E2 recovery 90.33%; S01-U1 front step 93.60%. M4 (100 W power bias) E2 penalty about .00279% vs nominal; M7 freeze E2 recovers 40.4% but loses to fixed 50:50. These are bounded synthetic examples, not generalized fault immunity. Existing bias detector can learn before detection; bias and loss changes are not always distinguishable. Retention alone worsens long-case energy; independent weighting improves the combined candidate, but weighting without retention was not tested. No post-campaign tuning. The holdout is a designated existing scenario not used for candidate tuning, not an independently sourced unseen drive cycle. Only one nominal driving profile and one noise seed evaluated. 80% stretch recovery not attained in S12/S13; universal convergence and parameter error not established. The comparison reference is same-cadence true-coefficient allocation, not a global energy optimum. Absolute energy benefits modest. The shortfall counts in long cases are nonzero and identical across strategies; do not claim perfect demand tracking.

## Reproduction
From package root (Python 3.10+ and GCC):
```
python scripts/verify_package.py
python scripts/build.py
python tests/test_v094.py
python tests/test_v095a2.py
python scripts/verify_mutations_v095a2.py
python scripts/run_campaign_v095a2.py build/a2_campaign --workers 3
python scripts/check_v095a2.py build/a2_campaign --report build/a2_audit.json
python scripts/run_live_v095a1.py build/a2_live --session 9502001 --estimator v095-adaptive
```
Use fresh output paths. Full campaign takes time and disk space (uncompressed raw evidence roughly 474 MB). On Windows C offline campaign requires GCC in PATH or WSL/Linux. Windows advisor requires Python only; QNX binary unchanged. Actual QNX target: use previously deployed v0.9.4 POSIX runtime and launch new Windows adapter with `--estimator v095-adaptive` for live regression; A1 HRT remains optional pending live target verification. No need to cross-build C for A2. Retain all failed attempts. See A1 runbook for scoped HRT deployment (historical pre-target-verification instructions).

## Evidence files
`evidence/v095a2/audit.json`, `comparison.csv`, fresh build/regression/test/mutation logs and host live link/timing audits. Separate evidence ZIP contains all original campaign CSVs and advisor JSONL, live traces and test logs. Historical v0.9.4/A1 evidence remains historical. This is a hackathon candidate, not an accepted production or safety release.
