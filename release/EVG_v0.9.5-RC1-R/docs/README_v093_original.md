# EVG–JEV v0.9.3 — dynamic foundation candidate

Distributed EV powertrain supervisor for QNX hackathon. v0.9.3 extends verified v0.9.2 nominal design with dynamic driving profiles, hidden motor-loss coefficient uncertainty, conservative independent EVG envelope, coherent offline electrical measurements, and fair comparison/pilot generation. **Linux host verified; QNX target build/run pending.** No adaptive estimator or predictive controller in this release.

## Start here

- `docs/ARCHITECTURE_v093.md`: equations, inputs/process/outputs, authority and limitations.
- `docs/QNX_RUNBOOK_v093.md`: target deployment and smoke commands.
- `data/predictive_pilot/`: Person B nominal-only 2,880 observation dataset and separate outcomes.
- `evidence/v093/comparison_report.json`: fresh host 32-run audit and 22 matched comparisons.
- `evidence/v093/`: new build/test logs, independent bounds audit, scheduled host smoke and raw traces. Other evidence folders and v092 documents are inherited history, NOT new verification.

## Reproduce

From package root, first `python scripts/verify_package.py`. Linux/WSL GCC: `python scripts/build.py`. Portable offline only (e.g. Windows MinGW GCC): `python scripts/build.py --offline`; native Windows offline build not exercised here. Python standard library is sufficient for core pilot/optimizer adapter. Run `build/host/test_v093`, then `python scripts/run_v093.py build/recheck_v093` (new dir), `python scripts/export_predictive_pilot.py build/recheck_v093 build/pilot_v093`, `python scripts/check_uncertainty_bounds.py` (Linux ctypes). Original protocol regression commands `python integration/test_protocol.py` and `python integration/check_model_parity.py` unchanged.

Example direct replay: `build/host/evg_dynamic_compare 1 3 nominal obs.csv outcomes.csv` (scenario 1..6; uncertainty 0..4; fixed|nominal|oracle; Python JEV through `scripts/run_jev_offline.py`). Direct C executable overwrites supplied output paths; use fresh paths. Reproduction wrapper refuses existing directories. Host scheduled smoke: `build/host/evg_qnx_rt_app --duration-sec 12 --mode strict --allocation optimized --drive 1 --uncertainty 3 --batch-log build/dynamic.csv`. Linux defaults SCHED_OTHER; this is not QNX timing evidence.

## Scope / limitations

Synthetic straight-line, fixed energized motor/inverter model, no physical vehicle validation. Strong disturbance U3 yields 1.472116 Wh / 0.249417% improvement potential vs nominal over S01 24 s at matched performance; fixed split itself beats wrong nominal optimum under this shift. No adaptive result yet. Nominal Python JEV is unchanged. No wire protocol extension, no dynamic live JEV, no measurement noise, no motor thermal dynamics. Retain v0.9.2 live mode for nominal baseline. `--drive` fixed/optimized only. QNX cross compilation not possible here; execute runbook next. Full production tests are not required for hackathon.

Fresh evidence and limitations: `docs/RELEASE_STATUS_v093.md`. A concurrent scheduled Linux run missed one release and stopped (exit 2); isolated retry passed. Both logs retained. All 64 offline CSVs reproduced byte-for-byte. The existing UDP wire/protocol is unchanged; dynamic live advisor integration remains v094 work.
