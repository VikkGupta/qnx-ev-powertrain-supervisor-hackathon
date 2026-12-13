# v0.9.1 verification report — host functional candidate
Baseline v0.9.0 evidence is historical and separately archived. Physical equations and JSON artifact unchanged; 26 inherited source/header/test/config/reference files byte-identical; only `src/evg_plant.c` changes by moving its parameter-index enum verbatim into `common/evg_plant_parameters.h`. Actual source comparison: `evidence/baseline_comparison.json`.

| Executed gate | Result | Evidence |
|---|---|---|
| GCC C99 -O2 -Wall -Wextra -Werror -pedantic | 10 executables + shared library built | build_host.txt |
| v0.9.0 regression native assertions | 322/322 | test_energy_v090, test_reference_vectors, test_guardian, test_guardian_time, test_dispatch, test_schedule_math .txt |
| New allocation assertions | 41/41 | test_allocation.txt |
| Independent quadratic scale oracle | 5005 cases, zero discrepancies | quadratic_oracle.json |
| Independent allocation reference | 1600 cases, zero discrepancies; 904 feasible (93 full/811 partial incl zero), 696 infeasible; all 904 final checks accepted | allocation_oracle.json |
| Allocation oracle numeric errors | max total error 8.731149137e-11 Nm; max preference-distance error 3.52616552e-7 | allocation_oracle.json |
| Original physical model mutants | 5/5 detected | physical_model_mutations.json |
| Allocation negative controls | 7/8 compiled mutants killed; removal of only upstream total-authority check masked by separate force-based check; removal of both killed. Expected masking explicitly recorded. | allocation_mutations.json |
| UBSan allocation test + offline comparison | Completed without UBSan report | ubsan_test_allocation.txt, ubsan_allocation_compare.txt, ubsan_trace_check.json |
| Offline independent CSV reconstruction | 12000 committed rows, zero discrepancies; command, direction, caps, slew, history, energy and matched performance | allocation_trace_check.json |
| Trace corruption negative control | Corrupted front command detected (2 violations) | trace_negative_control.json |
| Scheduled host diagnostic final build | Fixed exit 2 (one skipped slot); optimized exit 2 (one skipped slot); transition exit 0 (400 batches) | runtime_host_final_*.txt |
| Earlier scheduled host strict transition | Exit 2, fail-stop on late wake; 1490 committed steps | runtime_host_transition.txt |
| QNX v0.9.1 target cross-build and run | NOT PERFORMED in container; run supplied campaign | QNX_RUNBOOK.md |

## Discovered and corrected defect
Initial independent oracle run found an avoidable 1.8417716 Nm regenerative shortfall at a rounded edge power root (case 926). Direct battery power evaluation differed from the polynomial root at the last bits; repeated t ULP probes did not necessarily move the affine shaft coordinates. Added bounded scaled interior probes, never relaxing the battery constraint. Exact reproducer is a new native test `edge root regression`. Removing the correction kills that test. Initial failure evidence retained in `allocation_oracle_initial_failure.json`. Full final oracle rerun passes. Numerical boundary-only conservative rejection is still possible outside the tested set.

## Offline comparison (same algorithm path; no scheduler)
400 batches x 10 substeps per scenario. The fixed and optimized traces use the same total demand, road, initial state and parameters, including required startup and reversal slew shortfall (70 steps each). Fixed 33.193615131 Wh, optimized 33.1238575532 Wh, 0.2101536% reduction in net chemical energy. Max wheel torque difference 1.136868377e-12 Nm; max speed delta 0 m/s; wheel work difference 0 J. All 4000 steps each committed. Separate 4000-step constant-demand transition scenario: fallback 200 batches, invalid preferences 100 batches; only first 30 substeps have startup shortfall, max post-startup torque error 2.27373675443e-13 Nm. No observed authority excess in these traces. This is simulated analytical preference, not Person B's optimizer, not a real drive cycle or calibrated saving. Raw CSV and reconstruction script are included.

## Timing and limitations
Scheduled host SCHED_OTHER is not the QNX target. The pre-label diagnostic runs include two passes and one timing fail; the final runs include one pass and two timing fails. All logs kept, including one harness-interrupted capture with no exit status (not a verdict). Strict timing acceptance and loaded/fault campaign remain open; no WCET or hard-real-time guarantee. Do not compare energy from scheduled runs with differing skipped slots. Final authority check occurs before time gate, not atomically with actuator use. No live IPC or source-age checking. New FI trace schema not implemented; legacy FI compilation explicitly rejected. Person B's actual branch/tests and joint parity not executed. Existing v0.9.0 QNX results not inherited as v0.9.1 acceptance. Synthetic coefficients and restricted forward straight-line model remain. This candidate is not a real-vehicle safety function.
