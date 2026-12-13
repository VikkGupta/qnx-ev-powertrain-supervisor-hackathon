# EVG–JEV v0.9.5 — Engineering build plan

Date: 2026-12-11 | Status: proposed implementation contract, not an accepted release
Owner: Person A (Vikunt); Person B owns optimizer and forecast work per existing handover.

## 1. Release mission and frozen boundaries
Improve adaptive energy recovery across long journeys, reduce full JEV processing time, and demonstrate useful QNX-native scheduling/timer performance with scoped process permissions. Preserve 100 Hz EVG, 1 ms integration, 20 Hz advisory cadence, UDP v1/v2 compatibility, independent EVG allocation/Guardian/dispatch, existing model calibration and nominal reference. No new protocol, dashboard, production safety claim, or unconditional MPC. C plant and constraints are frozen except for a separately reviewed, evidenced defect. v0.9.6 Studio follows acceptance; v1.0 is the demonstration release.

## 2. Inputs and evidence freeze (A0)
| Input | SHA-256 / location |
|---|---|
| EVG_v0.9.4.zip | aa3da5cf9b49e956daa1fadb5abd8104889bc61ad90005d5b5a570312043fba2 |
| EVG_v0.9.4_Evidence.zip | 23111a0b17ab076b5fa1563c2b7f05d0ea33c829736fe6f384acf0636e8040e2 |
| timing_evidence.zip | 18f23b40b2366a8c8d591c062c0b58b6a8feb65781eeb017711feb05a8f47cdb |
| hrt_benchmark.c | 5d06b0bacb2ffb20623f5408e83ee69479b6e893e1fddfe5ddc2af2be7a85329 |
| Person B scope | EVG_JEV_v0.9.5_Person_B_Handover.md |
| Target evidence | target_evidence.zip; user-provided QNX live/dropout console records |

Hashes of the four listed inputs checked in the workspace; timing archive ZIP CRC check passed. Archive has 8 aggregate reports T00–T03, H00, H01, H02 (denied), H02_authorized. First authorized HRT run exists in chat only. Do not imply raw per-release telemetry exists in this archive. Record commit/tag, SDK version, QNX image, VM settings, compiler, host environment, configuration hashes and seeds. Remote baseline tag not independently verified here. Preserve original historical reports and include adverse outcomes.

Baseline recovery (matched mechanical work, same-rate oracle20): S01-U3 88.68%; S12-U3 15.92%; S13-U5 51.16%; S01-U3 100 W noise 89.54% on seed 731. Mean JEV ~16.96 ms Windows. QNX live S01 2398/2400 advised batches, dropout 2254/2400, zero reported deadline misses or expired steps; actual restart on QNX pending. QNX baseline standalone POSIX mean/P99/max 1592.969/2106.101/4739.200 us; native default 1355.134/1880.988/10792.688 us and one full-period-late release; HRT authorized 587.049/1070.908/4359.429 us, zero full-period-late releases. Prior authorized run 601.310/1053.196/3132.348 us. Standalone comparisons have limited repeats and unequal launch contexts. 63.15% mean reduction is descriptive, not an application-level improvement or hard bound.

A0 actions: verify tag and clean worktree, check package and reproduce host verification. Use fresh directories for each experiment. Existing commands (from runtime/EVG_v0.9.4):
```
python scripts/verify_package.py
python scripts/verify_v094.py
python scripts/run_campaign_v094.py build/recheck094
python scripts/check_v094.py build/recheck094 --report build/recheck094/audit.json
```
Check each script's help/README for required arguments and existing output path rules. Reproduce original nominal regression with check_baseline_v094.py and original nominal evidence. Do not relabel old outputs as new runs.

## 3. Person A workstream (ordered commits)

### A1 — QNX runtime services (RT95)
Existing main: app/evg_qnx_rt_main.c, wait_until_monotonic(), scheduling setup, release/dispatch checks and bounded batch trace. Keep default POSIX behavior and inherited priority when new options omitted. Proposed narrow implementation: common/evg_runtime_timer.h + src/evg_runtime_timer.c, or equivalent small static helper if simpler. QNX guarded by __QNXNTO__. Build integration: scripts/build.py and scripts/build_qnx_runtime.cmd. Do not move control/dispatch logic into OS adapter.

- RT95-01: modes `--timer posix|qnx-native|qnx-hrt`; native default primarily diagnostic. Optional `--timer-tolerance-ns 10000`, validated against OS support; `--priority` optional; CPU affinity initially via `on -C`, verify actual mask if claimed. Preserve scheduler default and report requested/actual settings.
- RT95-02: HRT initialization probes permission before the control loop. Use documented TimerTimeout(CLOCK_MONOTONIC,TIMER_TOLERANCE,...) then TimerTimeout(CLOCK_MONOTONIC,_NTO_TIMEOUT_NANOSLEEP|TIMER_ABSTIME,...). Reapply tolerance as required for each timeout/retry. Respect stop signals, EINTR and early wake; never dispatch early or advance simulation to catch up. Treat a past deadline using existing strict/diagnostic policy. Fail visibly on explicit unavailable HRT, invalid input or timer error; do not silently fall back.
- RT95-03: admin-authorized scoped high_resolution_timer capability, run as UID/GID 1000, log actual real/effective identity and scheduler. Verify HRT denied for unprivileged process and accepted for the scoped one. Review privilege/inheritance configuration; do not claim only one ability is held without inspecting ability policy. No global clock change, root EVG or persistent account escalation. Use a reviewed executable from an administrator-controlled deployment path for privileged launch.
- RT95-04: separate versioned timing CSV, after-loop export, bounded storage. Per release: scheduled deadline, observed wake, decision/last dispatch, batch end, CPU/elapsed ns, inter-arrival, deadline state, missing/early/interrupt count and slot/session. Include rejected/failed slots, mark incomplete samples. Use same instrumentation on both backends. Fix inherited v0.9.3.1 report label. Confirm actual timer settings and metadata. No control-loop file I/O or unbounded allocation.
- RT95-05: test seam with injectable clock/wait failures, denied HRT, EINTR/stop, early return, exact/late boundaries, deadline overflow, wrong CLI, unsupported host backend, missed-slot policy, trace capacity. Mutations: skip absolute flag, dispatch early, ignore denied ability, permit late dispatch, silently fallback. Ensure tests catch each. Host mock tests are not QNX validation.
- RT95-06: actual cross-build and run matrix: RR10 POSIX, RR20 POSIX, FIFO20 POSIX, FIFO20 native default, FIFO20 HRT. Optional CPU0/CPU1 affinity comparisons after main screening. Compare POSIX and HRT under same scoped launcher and verified identities. At least five randomized/blocked 24 s repeats per primary configuration; no JEV first, then live JEV, then controlled host/guest load. Report per-run mean/p99/p99.9/max, response time (batch end minus release), missed/expired dispatches and all failures. Proposed promotion rule: no observed strict violations in accepted workload, no physical regression, median of per-run mean AND p99 improve at least 20% versus FIFO20 POSIX, disclose tail variability and load effects. Stretch targets: mean <=250 us, p99 <=500 us, max <=2 ms. Targets not guarantees. Native default not promoted on prior evidence. If HRT cannot meet promotion gate, keep POSIX default and document optional experimental backend.
- RT95-07: current EVG_RT_MAX_SECONDS=60, EVG_RT_MAX_CYCLES=6000; S12/S13 full target duration cannot currently run. Offline long journeys remain mandatory. If full QNX 180/600 s runs needed, make separate bounded-capacity change after sizing static arrays and checking memory/overflow/export behavior. No loop reset or segmented restart represented as a continuous 600 s run. If not implemented, report target long-run coverage limitation, run supported target windows and offline full journeys.

References: QNX SDP 8.0 TimerTimeout API https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html ; timer guide https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/timing_tolerance.html . 10 us is requested tolerance, not guaranteed latency.

### A2 — Estimator diagnosis (EST95-D, no algorithm changes yet)
Current integration/adaptive_jev/estimator.py decays info and prior by lambda^(dt/50ms), lambda=.98. Information half-life ~1.72 s. Regressor x=(tau/100)^2 implies information contribution x^2 proportional to tau^4. Low torque sets q=0 immediately; supervisor.py uses q=min(front.q,rear.q). Strong residuals incur down-weighting and q reduction; bus trust gate can veto both. These are source-confirmed mechanisms, not yet quantified causes of long-journey loss.
Replay S01/S12/S13 baseline logs; plot per-axle torque, information, estimate vs evaluator truth, residual, sigma, q, bus validity, nominal/adaptive beta, constraints and loss opportunity over time. Measure coverage and energy-weighted opportunity lost by reason: insufficient excitation, invalid data, residual confirmation, projection, optimizer constraints, stale advice. Separate low instantaneous observability from retained model knowledge. Ablate each mechanism one at a time (offline only), preserving measurement-invalid veto and reference. No true coefficients to runtime.

### A3 — Candidate estimator and confidence (EST95-C)
Add selectable v095 candidate (e.g. adaptive_jev/estimator_v095.py and config/estimator_v095.json); freeze v094 estimator and choose versions explicitly in supervisor. Define per-axle parameter uncertainty, current observation quality/excitation, change/fault state and advisory eligibility separately. Candidate: information update only with valid coherent samples, bounded uncertainty growth during gaps/low excitation, residual-confirmed change adaptation/reset with robust outlier gating. Do not treat absence of evidence as confidence in a new parameter. Use conservative joint beta authorization; avoid simply replacing min(q) with max(q). Permit asymmetric parameter knowledge only when candidate split is justified under uncertainty of both axles; retain nominal fallback. Confidence is heuristic unless independently calibrated.

Compare four ablations: retention only; change detection only; uncertainty-based blend only; combined. Keep simplest winner that meets gates. Independent scalar analytical reference and batch weighted least-squares comparison; motor coefficient bounds/regen signs, zero torque, invalid age/order, noisy data, step/ramp/drift, low excitation, freeze, recovery and restart. Inject hidden coefficient step during low torque: cannot detect without excitation; bound retained trust and require requalification when excitation returns. Report estimation error, time to +/-0.01 W/Nm^2 sustained for 1 s after adequately excited change (3 s stretch, not unconditional), false alarms and valid adaptive coverage. No forced excitation or demand manipulation. Truth used only in evaluation. No joint bias state unless identifiability demonstrated; scalar coefficient and DC bias can be confounded at constant torque.

### A4 — Measurement and communications integrity (F95)
Preserve coherent measurement validity and source/receipt lease logic. Exercise M0–M11 with fixed predeclared seeds, systematic power bias, delay, frozen/duplicate timestamps, missing/nonfinite data, mixed disturbances, both-axle changes and unobservable regimes. Distinguish invalid measurement (nominal advice or explicit unavailable) from invalid current demand (no usable advice); use independent fallback on EVG. Faults: dropout and recovery, actual JEV process kill/restart with same session, replay/wrong session, stale source/receipt, NaN/Inf/out-of-range beta, incompatible demand/zero/sign transitions, corrupt packet, infeasible preferences and binding constraints. Validate reject reason, no authority violation, no expired nonzero dispatch, fresh recovery, no stale restart sequence. Not all transport faults can be detected/authenticated; do not claim cybersecurity certification. QNX raw target traces and advisor logs required; cross-machine clocks not directly subtracted; use source/receipt in target domain and separate advisor processing duration. Test no-advice path independently.

## 4. Person B (parallel, existing handover governs)
B1: accelerate actual shared_model.optimize / Supervisor.decide path (both nominal and adaptive searches); preserve 201-point grid as frozen comparator. Independent objective/feasibility checks incl regen and active constraints; same classification, valid finite beta; no objective regression > max(0.1 W, 1e-6*abs(reference W)) on agreed inputs. Full advisor mean <=10 ms on same Windows host; median/tails and p99 <50 ms screening target. No hidden truth.
B2: persistence/trend and candidate forecast comparison at 50/100/250/500/1000 ms, all profiles, causal alignment, prefix invariance, bias/MAE/RMSE/interval coverage and width. Replacement optional; freeze numeric selection rule and independent evaluation sets before tuning. Previously examined S12/S13 are regression sets, not genuinely blind holdout. New sealed seeds/trajectories required for generalization claims.
B3: perfect-preview feasibility with identical coefficient knowledge, cadence, demand, constraints, state transitions and terminal accounting; compare to instantaneous optimal reference; separable no-benefit sanity case. Predeclare useful benefit relative to numerical uncertainty. Negative result is valid. B4 predictive controller only if B3 justifies it; otherwise forecasts diagnostic. B5 schema/telemetry, no UI.
Additive modules integration/jev_v095_b/, tests/person_b_v095/, scripts/person_b_v095/. A owns shared supervisor.py/shared_model.py integration. B does not alter C, UDP, estimator or shared calibration without agreed patch.

## 5. Joint integration and verification (I95)
Run four variants: v094 A0B0, A-only A1B0, B-only A0B1, A+B A1B1. Fixed POSIX scheduling for offline algorithm comparisons; test timer backend separately on target (same binaries, model, input, instrumentation). Record commits/configs. Compare same-rate oracle20, nominal deterministic baseline, fixed split and nominal JEV as useful. Recovery R=(E_nom-E_candidate)/(E_nom-E_oracle20); undefined for opportunity <=1e-6 Wh per existing auditor, always report absolute Wh and total energy saving percentage. Match torque/speed/distance/wheel work and shortfall using existing check_v094 tolerances (1e-7 Nm, 1e-8 m/s, 1e-7 m, 1e-4 J and equal shortfall count); review tolerances without loosening to rescue candidates. Check independent energy accounting and authority <=1e-8 Nm numerical tolerance. Report systematic faults and full matrix, not best runs.

Core matrix: S01 U0/U3, S12 U0/U3, S13 U0/U5; all original nominal profiles regression; M0/M2 multi-seed on primary cases, full M1–M11 on S01 plus targeted long-journey faults, front/rear/both drift, regen and constraint binding. Suggested predeclared M2 seeds 731 (historical), 1709, 2713, 4001, 7919 (new evaluation if never used); freeze before candidate tuning. At least one new evaluator-only unseen demand/change schedule. Retain all failed runs. No change to physical truth for better scores. Test independent auditors with deliberately mutated traces and known analytic cases; check source time/receipt/demand/sign logic independently of Guardian implementation.

## 6. Release gates (existing handover + proposed runtime extension)
| Gate | Mandatory acceptance / decision | Owner |
|---|---|---|
| G95-01 | Nominal regression; 14 historical CSV parity where applicable; original C tests and v1/v2 compatibility; protect core | A+B |
| G95-02 | B optimizer parity, boundary/fault evidence, no future or truth leakage | B+A review |
| G95-03 | Causal forecast evaluation; documented preview go/no-go | B |
| G95-04 | S01/S12/S13 noise-free >=80% recovery, matched mechanical performance, absolute Wh | A+B |
| G95-05 | U0 <=0.05% penalty on S01 and proposed extension to S12/S13; M2 >=50% on every predeclared S01 seed (proposed stricter criterion), report distributions on long cases; bounded estimates and safe abstention | A+B |
| G95-06 | Full integrated JEV mean <=10 ms; tails/p99 screening <50 ms; zero observed expired nonzero dispatch and authority excess >1e-8 Nm | A+B |
| G95-07 | QNX baseline >=90% eligible advice coverage (also report overall coverage and explicit denominator), zero strict misses/overruns; dropout, actual restart, adverse advice evidence | A |
| G95-08 | Independent matched-performance audit, raw logs, manifests, repeatability, limitations and failed runs retained | A+B |
| G95-09 (new) | POSIX unchanged; HRT explicit permission/identity/error handling and controlled comparison. HRT promotion subject to RT95-06; if not met, keep POSIX default, report HRT experimental rather than block unrelated algorithm release | A |

Freeze proposed new thresholds, seeds and comparison rules before tuning. A hard authority, chronology, expiry, regression or target correctness failure blocks release. Missed energy targets block the stated performance acceptance; any reduced-scope release needs explicit recorded decision and must not be called full pass. No optional dashboard work used to conceal failures. No claims of production safety or guaranteed worst-case timing from VM runs.

## 7. Git sequence and delivery
Existing branches feature/adaptive-estimator-v095 (A), feature/jev-optimizer-v095 (B), baseline release/v0.9.4 and tag v0.9.4. Verify remote hashes before edits. In C:\QNX\EVG_v095_Git:
```
git fetch origin --tags
git switch feature/adaptive-estimator-v095
git status --short
git rev-parse v0.9.4
git ls-remote origin refs/heads/release/v0.9.4 refs/tags/v0.9.4 'refs/tags/v0.9.4^{}'
```
Check peeled tag matches baseline commit; do not reset dirty legacy root. A commits in sequence A0 plan/evidence, A1 runtime + tests, A2 diagnosis, A3 candidate + tests, A4 fault tests. B commits additive candidate and standalone evidence. Integrate on new integration/v095 branch from verified A tip; review B diff before merging; shared wiring separate commit; run factorial campaign and target gates; review both owners. Tag v0.9.5 only at acceptance, package source and separate raw evidence, generate manifest. Keep archive source and probe hashes, logs, commands, exit codes, test-to-requirement trace, environment manifest, numerical audit and summary. Proposed release files: EVG_v0.9.5.zip, EVG_v0.9.5_Evidence.zip, docs/VERIFICATION_v095.md, docs/QNX_RUNBOOK_v095.md, docs/REQUIREMENTS_TRACE_v095.csv, docs/RELEASE_STATUS_v095.md. No version is implemented by this plan.

## 8. Practical sequencing and stop rules
First A1 (runtime isolated from learning), then A2 evidence, A3 ablations, A4 adverse live tests. B works concurrently. A1 target comparison can start while B develops; long full target runtime extension only if needed. Stop expanding native features after HRT/identity/telemetry; kernel tracing optional for unexplained tails, no APS/native IPC redesign. Integrate A+B only after component tests. Dashboard begins after acceptance. For jury: separate observed timer improvements from actual EVG system performance; report absolute Wh and recovery metric with denominator; distinguish demonstrated fallback from certified safety. Current blockers: actual application HRT integration, repeated controlled target tests, long-journey estimator performance, actual QNX restart, B deliverables, remote baseline verification. No code change or new runtime test performed by this planning document.
