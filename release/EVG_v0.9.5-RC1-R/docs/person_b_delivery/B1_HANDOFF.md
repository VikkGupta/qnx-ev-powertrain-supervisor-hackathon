# Person B v0.9.5-A2 — Faster optimizer candidate handoff

**Date:** 11 December 2026  
**Baseline:** EVG v0.9.5-A2 supplied by Person A  
**Status:** Candidate submitted for review; not yet integrated or jointly accepted.

## 1. Summary

Person B has implemented an additive `FastTorqueSplitOptimizer` candidate. The original `TorqueSplitOptimizer` remains unchanged and is the reference implementation. The candidate uses the same bounded beta grid, objective, torque conversions, motor and battery feasibility rules, tie-break behaviour, statuses and result dataclasses. It reduces repeated computation and per-candidate object allocation inside the search.

Windows verification on Person B's machine:

- Python 3.14.6, Windows 11 build 26300.
- Package integrity: 279/279 files matched before candidate edits.
- `tests/test_v094.py`: 8 passed.
- `tests/test_v095a2.py`: 9 passed.
- New fast optimizer tests: 13 passed.
- Existing Person B `tests/jev_v09`: 138 passed.
- Full recorded-input A2 benchmark: 2,143 distinct operating-point comparisons; 0 parity failures.

## 2. Candidate files

- `integration/jev_v095_b/optimizer.py`
- `integration/jev_v095_b/README.md`
- `tests/person_b_v095/test_fast_optimizer.py`
- `tests/person_b_v095/README.md`
- `scripts/person_b_v095/benchmark_optimizer_a2.py`
- `scripts/person_b_v095/README.md`

The original optimizer under `integration/person_b/scripts/jev_v09/torque_split_optimizer.py` was not changed. The shared `integration/shared_model.py`, `integration/adaptive_jev/supervisor.py`, estimator, C runtime, QNX settings, UDP protocol, model parameters and Guardian limits were not changed.

## 3. Windows performance results

Full benchmark command:

```powershell
python scripts\person_b_v095\benchmark_optimizer_a2.py --repeats 3 --warmups 3
```

| Workload | Reference mean | Candidate mean | Approx. mean speed-up | Reference P99 | Candidate P99 | Candidate maximum |
|---|---:|---:|---:|---:|---:|---:|
| 60-second nominal (1,200 rows × 3) | 5.938 ms | 1.076 ms | 5.52× | 13.524 ms | 2.435 ms | 24.557 ms |
| Adaptation nominal (480 × 3) | 5.142 ms | 0.967 ms | 5.32× | 12.682 ms | 1.849 ms | 3.588 ms |
| Adaptation effective coefficients (463 × 3) | 5.122 ms | 0.990 ms | 5.17× | 12.103 ms | 2.164 ms | 5.002 ms |

P50/P95/P99/max and timed sample counts are included in `evidence/windows/windows_benchmark_summary_from_terminal.csv`. The Windows summary was transcribed from Person B's PowerShell output. The raw Windows CSVs remain on Person B's Windows machine at the paths recorded in `evidence/windows/windows_test_summary_from_terminal.txt`; attach them separately if row-level timing evidence is required.

The candidate is approximately 5.2–5.5× faster by mean optimizer-call time on these recorded workloads. The 60-second candidate maximum of 24.557 ms is a retained outlier despite a 2.435 ms P99 and should be investigated. Do not remove it from evidence.

An earlier Linux development-container run is included separately under `evidence/linux_preliminary/`. It is preliminary and must not be mixed with the Windows results.

## 4. Correctness scope

The benchmark evaluated:

- 480 nominal cases from `qnx_v095a2_hrt_adaptation_001.jsonl`;
- 463 distinct adaptive-effective coefficient cases from the same log (cases identical to nominal coefficients were skipped as duplicates);
- 1,200 nominal cases from `qnx_v095a2_hrt_60s_001.jsonl`.

Total: 2,143 distinct old/new optimizer comparisons. The recorded `beta` was not passed as an optimizer input. Future observations were not used by the optimizer. Status and beta were compared; objective differences were checked against the agreed tolerance in the benchmark script. Reported parity failures: zero.

These are recorded synthetic operating-point replay cases, not independent physical validation or a full closed-loop integration acceptance test.

## 5. What was optimized

Inside each grid search, the reference implementation creates full motor evaluation objects, calls the battery evaluation method for candidates, and creates a full candidate object for each feasible grid point even though only the best candidate is ultimately returned.

The faster candidate:

1. Validates the same public inputs.
2. Prepares SOC-dependent OCV and temperature-dependent resistance once per optimizer call, because these do not vary with beta within that call.
3. Caches model parameter/limit references outside the candidate loop.
4. Calculates the unchanged motor-loss and power equations as scalar values inside the loop.
5. Calculates the same battery current, voltage, chemical power and feasibility checks inline.
6. Tracks only the current best beta/objective during the search rather than allocating result objects for every candidate.
7. Re-evaluates the winning beta using the original motor and battery model methods and constructs the normal public result objects once.

No physical model coefficients, objective function, constraints, candidate grid or control authority were changed.

## 6. Integration request

The existing adapter contract remains:

```python
optimize(o, grid=200, coefficients=None) -> (status, beta, objective_w)
```

Please review the candidate and, if accepted, connect it through an isolated change in the shared adapter/supervisor. Person B has intentionally not modified those shared files. Keep the original optimizer available behind a configuration/fallback switch for A/B comparison and rollback.

Please measure the complete `Supervisor.decide()` path after integration, including nominal and adaptive searches. Optimizer-call times alone do not prove the full JEV mean ≤10 ms target. Re-run closed-loop and QNX acceptance tests after integration.

One review point: the candidate uses `BatteryModel._ocv_at_soc()` and `_resistance_at_temperature()` as internal helpers to precompute the unchanged battery quantities. Please review whether this private-helper reuse is acceptable or whether an explicit reusable battery operating-context method should be exposed. This does not change model parameters or the battery equations.

## 7. Reproduction commands

From the A2 package root:

```powershell
python -m pytest tests\person_b_v095\test_fast_optimizer.py -q

Push-Location integration\person_b
python -m pytest tests\jev_v09 -q
Pop-Location

python scripts\person_b_v095\benchmark_optimizer_a2.py --repeats 3 --warmups 3
```

The package-level and A2 test commands are:

```powershell
python scripts\verify_package.py
python tests\test_v094.py
python tests\test_v095a2.py
```

## 8. Requested review / next actions

1. Review candidate source and tests.
2. Confirm whether the private battery helper calls are acceptable.
3. Connect the candidate to the existing `shared_model.optimize()` contract in an isolated integration change.
4. Measure full `Supervisor.decide()` latency on the agreed Windows environment.
5. Run closed-loop comparisons and QNX acceptance checks.
6. Keep the original optimizer as fallback unless the integrated candidate passes review.

**Release status:** Person B's candidate has passed its current component and replay checks, but it is not yet a jointly accepted v0.9.5 release component.
