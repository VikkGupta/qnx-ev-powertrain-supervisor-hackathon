# EVG–JEV | EV Powertrain Supervisor

QNX Global Hackathon — integrated release v0.9.5-RC1-R. **AI for intelligence. QNX for control.**

EVG is the independently authoritative C supervisor running natively in QNX 8.0 x86_64; JEV is a Python advisory estimator and energy-aware torque-split optimizer on the Windows host. The synthetic dual-motor vehicle plant integrates at 1 ms; EVG schedules at 100 Hz with strict fail-stop. JEV cannot directly command the plant.

## Final measured results

| Result | Evidence |
|---|---|
| 21/21 release jobs passed | 20 full-duration, 1 intentional fail-stop |
| 180 s integrated endurance | 18,000 control cycles, 99.9667% advised steps |
| 12 invalid-advice fault categories | R04.01–R04.12 |
| 0.2223% lower chemical energy | R01 vs R02, matched simulated scenario |
| Constraint enforcement, lease, restart, dropout, measurement faults | R03, R05–R07, R09–R10 |

[Current release status and limitations](docs/RELEASE_STATUS.md) · [Final evidence](evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/README.md) · [Replay data](studio/replay/)

## Repository layout

- `release/EVG_v0.9.5-RC1-R/`: pinned integrated C/Python source, configuration, tests, historical baseline material, V6 coordinator and QNX application cross-builds. The 311-file source manifest is preserved verbatim.
- `release/RVC-01-KA/`: exact campaign orchestration scripts plus tests and documentation.
- `evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/`: selected final traces, audit reports, metrics, provenance.
- `studio/replay/`: four full-resolution recorded replay datasets, not a live dashboard.
- `jev/optimizer/` and `tests/jev/`: original contributor snapshot retained for attribution and component tests. Older reserved directories are not the integrated runtime.

## Local verification

From repository root, PowerShell with Python 3.12:

```powershell
$env:RVC01_ROOT = (Resolve-Path .\release\EVG_v0.9.5-RC1-R).Path
py -3.12 -B .\release\RVC-01-KA\scripts\release\run_rvc01.py --local-check
py -3.12 -B -m unittest discover -s .\release\RVC-01-KA\tests\release -v
py -3.12 -B .\scripts\verify\verify_submission.py
```

For QNX cross-build and deployment, see [frozen runbook](release/EVG_v0.9.5-RC1-R/START_HERE_RC1R.md) and [campaign README](release/RVC-01-KA/README.md); set up the expected target, network and local profile. Historical status wording in the immutable release predates native verification. Do not rebuild into the pinned build folder if reproducing exact binaries. QNX SDP is not included.

## Attribution and scope

Existing contributor code and licence notices are retained. The final submission is a synthetic-plant research demonstrator, not a road-ready controller. The dashboard UI and final video are pending. See [limitations](docs/RELEASE_STATUS.md).
