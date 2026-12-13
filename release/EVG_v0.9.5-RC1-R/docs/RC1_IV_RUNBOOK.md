# v0.9.5-RC1-IV — host integration candidate

This package implements RC1-I and RC1-V only. C, QNX timing, Guardian, protocol and physical configuration are unchanged from A2. RC1-R (expiry fix) and RC1-Q (target acceptance) are not implemented. T02 failed in A2; do not claim resilience or hard real time. Reference remains default; fast requires explicit selection. Do not overwrite your frozen A2 source or deploy a new QNX binary for this phase.

## Windows CMD — installation

Extract the source ZIP into `C:\QNX`, preserving the root directory `EVG_v0.9.5-RC1-IV`. Verify the manifest:

```bat
cd /d C:\QNX\EVG_v0.9.5-RC1-IV
python scripts\verify_package.py
python integration\jev_udp_adapter.py --help
```

For the full paired supervisor replay, extract `target_evidence_A2.zip` beside this directory (`C:\QNX\target_evidence_A2`). Close any old advisor and other heavy workloads. Run from Windows CMD (not QNX):

```bat
python scripts\benchmark_rc1iv.py benchmark_windows_001 ..\target_evidence_A2\qnx_v095a2_hrt_adaptation_001.jsonl ..\target_evidence_A2\qnx_v095a2_hrt_60s_001.jsonl
```

The output folder must not exist. Three interleaved repetitions by default, full M0 sensor + supervisor computation, no UDP or disk logging inside timer. Report every tail outlier, including >=50 ms. The Windows target is mean <=10 ms and P99 <50 ms on each workload; this is not WCET. Record Windows host power/load conditions separately.

## Optional live smoke (old A2 C binary, new advisor)

Windows CMD, after benchmark: `python -u integration\jev_udp_adapter.py --v2 --mode adaptive --estimator v095-adaptive --optimizer fast --bind 192.168.12.1 --peer 192.168.12.128 --port 49094 --session 9511001 --log rc1iv_live_001.jsonl`

QNX root terminal after LISTEN (fresh session and folder for each run):

```sh
cd /data/evg_a1_admin && mkdir rc1iv_live_001 && chown 1000:1000 rc1iv_live_001 && (on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p 20f ./evg_qnx_rt_app --duration-sec 24 --scheduler fifo --priority 20 --timer qnx-hrt --timer-tolerance-ns 10000 --mode strict --allocation live --jev-v2 --jev-host 192.168.12.1 --jev-port 49094 --jev-session 9511001 --drive 1 --uncertainty 3 --batch-log rc1iv_live_001/batches.csv --timing-log rc1iv_live_001/timing.csv > rc1iv_live_001/runtime.txt 2>&1; rc=$?; echo $rc > rc1iv_live_001/exit.txt; echo EXIT=$rc)
```

Stop advisor with Ctrl+C after target EXIT. Preserve failures and collect target files. This is diagnostic only; the known expiry torque interruption is not fixed, and intermittent deadline failure is unresolved. Do not use on a real vehicle.

## Host reproduction (Linux with GCC, Python 3.10+ and pytest)

```sh
python scripts/build.py
python -m pytest -q tests/test_v094.py tests/test_v095a2.py tests/person_b_v095 tests/test_rc1iv.py integration/person_b/tests/jev_v09
python scripts/run_campaign_rc1iv.py build/rc1iv_campaign --workers 3
python scripts/verify_rc1iv.py build/rc1iv_campaign build/rc1iv_audit.json
python scripts/verify_optimizer_rc1iv.py build/rc1iv_optimizer.json ../target_evidence_A2/qnx_v095a2_hrt_adaptation_001.jsonl ../target_evidence_A2/qnx_v095a2_hrt_60s_001.jsonl
```

The campaign uses 9 scenarios/conditions x 4 configurations: E0 reference/fast and E2 reference/fast. Additional S03 coast, S04 regen and S06 variable grade/friction complement primary profiles and M2 noise seed 731. All outputs have a per-run manifest; optimizer choice appears in JSONL. B2 remains diagnostic. No physical operating-mode extension or prediction-based actuation. Existing README and historical reports refer to frozen A2 evidence, not new target measurements. `scripts/person_b_v095/benchmark_optimizer_a2.py` and `evaluate_forecast_a2.py` are supplied tools; their default sibling dataset paths are unchanged.
