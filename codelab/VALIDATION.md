# Validation record

## Initial development checks

Development environment: Linux POSIX container, GCC, Python 3.13. QNX SDP and QNX target were unavailable during this phase.

| Check | Observed outcome |
|---|---|
| GCC compilation, warnings treated as errors | 3/3 targets built |
| Auditor tests | 8/8 passed, including 11 field mutations in one parameterized test |
| Original R08 trace | 18,000 rows, 0 observed misses, 8.999857 ms max completion response; published hash matched |
| Original public reviewer verification with additive codelab | PASS (21 recorded cases, dashboard and timing checks) |
| Linux hello and periodic tasks | Executed; a 100-sample run reported zero misses |
| Linux fallback-only test | 100/100 commits and 100 fallback in completed individual runs |
| Linux short UDP sequence | 130/130 commits, 81 advised, 49 fallback, 10 invalid datagrams; independent audit PASS |
| Linux intentional late slot | 20 rows, 19 commits, exit 2, audit PASS |
| Linux multi-process kill/restart | Two attempts stopped unexpectedly at slots 42 and 41; FAIL for full run |
| Linux combined host suite | Latest attempt stopped in fallback-only case at slot 83; FAIL for full run |

The short UDP test sent the same four phases directly from the Python test harness; it is **not** a successful process-kill test. Another longer UDP sequence reached recovery but stopped unexpectedly later. No deadline or fail-stop threshold was relaxed. Host scheduling disturbances are not evidence of QNX performance. The source logs for host execution are transient development output; the native acceptance evidence should be collected and retained locally as described in LOCAL_VALIDATION.md.

The optional `--host-integration` suite intentionally fails if there is an unexpected timing stop. The default offline verifier is not a timing-sensitive live test. The subsequent native test outcomes are recorded below. The 21/21 frozen EVG campaign does not validate this new teaching software.


## Native acceptance run — 14 December 2026

Source: operator-provided Windows CMD, QNX SSH, host advisor and audit transcripts. The reported tests used the unchanged teaching binaries built with QNX SDP 8.0 for x86_64. The three CSVs are kept separately from this transcription; the reported SHA-256 values allow the original files to be checked when collected. See [native evidence](evidence/README.md).

| Test | Reported outcome |
|---|---|
| QNX cross-build | 3/3 targets: hello, periodic, supervisor |
| Native hello | `Hello from native QNX!`, exit 0 |
| Periodic, standard timer | 100 samples; 10 ms period; max response 3.225667 ms; zero observed violations; exit 0 |
| Supervisor fallback, FIFO 22 | 100 rows, 100 commits, 100 fallback, no invalid packets; max committed gate response 1.346116 ms; exit 0; audit PASS |
| Supervisor recovery, FIFO 22 | 1500 rows, 1500 commits, 507 advised, 993 fallback, 46 invalid packets; ordered recovery observed; max committed gate response 8.208133 ms; exit 0; audit PASS |
| Expected late stop, FIFO 22 | 20 rows, 19 commits, slot 20 rejected; max committed gate response 0.976704 ms; exit 2; audit PASS |
| Optional HRT | Both periodic and supervisor rejected the tolerance request (operation not permitted), exit 1 |

Supervisor READY output reported FIFO priority 22, UID 1000 and a counter frequency of 2,688,002,000 cycles/s. The host transcript records distinct processes started and killed for shares 75, invalid 150 and recovered 25. The native recovery audit verified the ordered trace sequence, not process termination by itself. The reported 1.791867 ms recovery margin is measured at the pre-commit gate, not a full cycle-completion or physical actuator measurement. No root privileges or HRT ability were added. Use the standard timer in the main tutorial; HRT remains optional and was not validated in this run.

The native tests passed under this reported configuration. This does not establish a hard-real-time bound, general reliability under all loads, or production safety. Earlier Linux failures remain disclosed above. The original EVG campaign is separate. Before publication, confirm the local CSV hashes and rerun both the codelab and original release verifiers.
