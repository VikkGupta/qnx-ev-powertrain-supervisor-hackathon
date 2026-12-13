# v0.9.5-A1 verification status (runtime candidate)

## Change boundary
Frozen source input `EVG_v0.9.4.zip`, SHA-256 `aa3da5cf9b49e956daa1fadb5abd8104889bc61ad90005d5b5a570312043fba2`; original manifest 249/249. Original source `app/evg_qnx_rt_main.c` and `scripts/build.py` modified; new runtime adapter in `app/evg_runtime_timer.[ch]`. All original files in `common/`, `src/`, `config/`, `integration/`, `reference/`, original tests and historical evidence retained byte-for-byte. The existing batch CSV schema is unchanged. No estimator, optimizer, plant, protocol, constraint, 100 Hz period, 1 ms model step, or 60 s cap change. New timing CSV uses schema 1 and optional bounded array (6000 attempted releases; pre-touched when enabled). Deadline arithmetic and strict/diagnostic policy remain the original implementation. `ClockCycles` sampling now occurs immediately after the validated timer observation, not before the monotonic wake read. Comparison must use the same A1 build and instrumentation for every backend.

## Fresh host verification
Executed on Linux x86-64, GCC (see environment.txt in evidence). No QNX SDK installed in this environment. Original 17 targets plus timer unit target built with C99, O2, Wall/Wextra/Werror/pedantic. Original `verify_v094.py` completed all 12 C executables, Python adaptive tests (8), protocol/model-parity/mutation and independent numerical tests. Original nominal regression: 14/14 byte-identical CSVs replayed using historical v0.9.3.1 nominal evidence. New timer component: 24/24 mock checks; seven deliberate timer-logic mutations detected; fake native API verifies tolerance/absolute flags and errno and detects missing-absolute mutation. Seven invalid/unsupported CLI cases rejected before the run. The fake API is not the QNX SDK and cannot validate the native ABI or timing. Auditor detects 11 deliberately corrupted traces/physical outputs.

| Test | Fresh result |
|---|---|
| Baseline POSIX non-live S01-U3 24 s | 2400 batches, 24000 steps, exit 0 |
| A1 POSIX non-live same workload | 2400 batches, 24000 steps, exit 0 |
| Non-timing trajectory parity | 2400 rows x 15 serialized fields, zero differences |
| Net / wheel energy, both | 590.222785007 / 506.515160417 Wh |
| A1 live UDP v2 POSIX 24 s | 2400 batches, 24000 steps, 480/480 accepted replies, 2399 advised batches, one fallback, zero reported expired steps, exit 0 |
| Live net / wheel energy | 588.918791416 / 506.515160417 Wh |
| Independent timing CSV screen | 2400/2400 rows each for non-live and live, zero chronology/coverage failures |
| Host late-release and batch-overrun counters | 0 in all three actual runs |

Non-live baseline and A1 host runs overlapped in time for functional parity only; they are not valid timing-performance comparisons. Live run used unmodified advisor, session 950101, localhost, SCHED_OTHER. Host Linux timing is not QNX timing. Evidence archive preserves full raw host logs, CSVs, advisor JSONL, exits, numerical audits and mutation results. Historical QNX timing reports are copied unchanged separately within the evidence archive; no new QNX data.

## Requirements / promotion status
| Requirement | Implementation | Evidence / remaining limitation |
|---|---|---|
| RT95-01 selectable modes, priority, POSIX default | implemented | host POSIX and CLI checks; native cross-build pending |
| RT95-02 HRT permission and absolute sleep | implemented | mock error/early/EINTR/stop tests; native flags mock; actual QNX pending |
| RT95-03 nonroot scoped launch, identity | implemented in binary and runbook | prior standalone feasibility only; integrated target verification pending. No claim about all other abilities |
| RT95-04 bounded per-attempt telemetry | implemented | fresh host traces and auditor mutation tests. `last_committed_gate_ns` is authorization sample, NOT timestamp of actual plant invocation. Incomplete rows use zero for unavailable values; skipped slots recorded as count, not fabricated observations. Fatal final clock failure can prevent trace export; log/exit remain required. |
| RT95-05 failure and boundary tests | partial | component mocks, native flag mutation, existing schedule/dispatch tests, trace mutations. Actual QNX injected failures, trace-capacity stress, signal tests on target remain open |
| RT95-06 repeated QNX comparisons | pending | target runbook; >=20% median per-run mean and P99 improvement, no strict violations/regression; target not claimed |
| RT95-07 long-run extension | deferred | 60 s cap unchanged; separate scope |

No QNX integrated HRT gain, worst-case bound, certified safety, full process ability audit, actual IPC separation, or new adaptive performance claim. G95-09 remains open until target runs and audit. POSIX is the default even if HRT passes; promotion requires review. This A1 package is not final v0.9.5; Person B integration and estimator work remain pending.
