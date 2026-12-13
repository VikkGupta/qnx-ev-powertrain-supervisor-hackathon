# Person A v0.9.0 verification — candidate report

## Executed on Linux x86_64 host
Strict GCC C99 -O2 -Wall -Wextra -Werror -pedantic. All eight executable targets and shared library compiled. See actual logs in `evidence/`.

| Test | Result |
|---|---|
| New energy/plant native assertions | 35/35 |
| Person B analytical vectors adapter | 145/145 (20 scenarios, including status and setup assertions) |
| Unchanged Guardian | 39/39 |
| Unchanged timebase | 18/18 |
| Unchanged dispatch | 23/23 |
| Unchanged schedule | 62/62 |
| Independent Decimal quadratic root/interval oracle | 5005 cases, 0 discrepancies; maximum lambda abs error 6.66e-16 |
| Selected mutation controls | 5/5 killed by intended assertion |
| UBSan energy and vector suites | Both completed, no UBSan reports |
| Original v0.8.3 plant and regression (separate build) | 23/23 + 13/13 |
| Actual default-configuration export | all 56 compiled values equal JSON; 10 shared operating points |
| Paired offline synthetic experiment | 4000 steps each; no constraint or matching failures |
| Scheduled host runtime execution | Blocked before run: inherited RR configuration returned EINVAL |
| QNX target | Not executed; no qcc in host environment |

## Paired offline experiment
Synthetic motors, straight-line, fixed 50:50 vs analytical 35.135:64.865 split. Four seconds of shaft-equivalent demand: 200 Nm, 100 Nm, -100 Nm, 0 Nm, 1s each. Same initial state and parameters, no Guardian or transition constraints applied by this offline runner. Both complete 4000 committed 1ms steps. Fixed net chemical energy 30.1896326873 Wh; analytical 30.1209808049 Wh; reduction about 0.2274%. Maximum speed difference 0 m/s, maximum wheel torque error 2.2737e-13 Nm and wheel work difference -4.3656e-11 J. Exact per-step data in `paired_synthetic.csv`. This is a deliberately restricted model illustration, not a drive-cycle validation or real-world efficiency result. Do not describe it as a JEV, AI or QNX benchmark. The analytical optimum is a test reference, not a production allocator.

## Design decisions and limitations
- Candidate adopts signed negative battery resistance coefficient to align B's vectors; joint approval outstanding. All loss data synthetic. Separate legacy archive instead of dual-mode executable to avoid changing legacy behaviour. New scope rejects cornering, mixed-sign requests and overspeed.
- Uses bounded monotonic-segment bisection instead of directly evaluating quadratic roots. Tests include a tangent/vertex case, disconnected regions, linear and constant cases. Roundoff can conservatively reject; finite random testing is not a proof over all floating-point inputs.
- State/energy commit tested under fixed-load thermal infeasibility, invalid command and unsupported steering. New runtime remains fixed requests/no advisory. New FI campaign, MATLAB differential, fully integrated C/Python parity, source-age checks, dynamic allocator, full timing/load tests and physical model calibration outstanding. Original source/evidence available in separate baseline; no new QNX results inherited.
- Original analytical vector adapter validates output status, not detailed reason codes. Grid reference in adapter is test-only. Reference pack Python adapter not run in this package; Person B's actual repository not included.
- Source and host verification only; no publication/tag or licence selected. Do not claim G1 joint acceptance or hackathon submission readiness.
