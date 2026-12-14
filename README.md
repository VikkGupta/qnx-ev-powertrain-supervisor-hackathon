# EVG–JEV | EV Powertrain Supervisor

QNX Global Hackathon — integrated release v0.9.5-RC1-R. **AI for intelligence. QNX for control.**

EVG is the independently authoritative C supervisor running natively in QNX 8.0 x86_64; JEV is a Python advisory estimator and energy-aware torque-split optimizer on the Windows host. The synthetic dual-motor vehicle plant integrates at 1 ms; EVG schedules at 100 Hz with strict fail-stop. JEV cannot directly command the plant.

## Video Demonstrations

- [EVG–JEV — Project Demonstration](https://youtu.be/6V1ow21BIjo)
- [Build, Break & Verify — QNX 8.0 Codelab](https://youtu.be/W14jhBRMOj4)
- [Step-by-Step Codelab](./codelab/README.md)

## Architecture and evidence

```text
 Windows host                       QNX 8.0 x86_64 guest
 +---------------------+            +---------------------------+
 | JEV: adaptive       | UDP advice | EVG: validation, limits,  |
 | estimator/optimizer |----------->| allocation and fallback   |
 | Python              |<-----------| SCHED_FIFO 22, qnx-hrt    |
 +---------------------+ observation+-------------+-------------+
                                                  | torque commands
                                                  v
                                     Simulated dual-motor plant
                                     10 x 1 ms steps per batch
```

EVG ran under UID 1000; JEV has no direct plant command authority. The architecture is runtime-assurance-inspired, not a certified safety architecture.

**21/21 recorded cases passed** (including one expected fail-stop); **63,700 control cycles**, **637,000 plant steps**. R03 completed 2,400 cycles with zero torque-shortfall steps despite advisor restart. R08 completed 18,000 cycles with maximum observed response **8.999857 ms** (10 ms deadline). The 0.2223% energy reduction is specific to one matched synthetic scenario.

[Reviewer guide and test matrix](docs/REVIEWER_GUIDE.md) · [Raw public evidence](evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/)

## Start here

**No QNX installation required for the recorded demonstration.** Clone this repository, then open [Jury Mode](studio/app/jury.html) locally in Chrome or Edge. Click Fullscreen and Play demo for a 64-second guided replay. For detailed signals and all 21 cases, open [Engineering Studio](studio/app/index.html).

From the repository root on Windows:

```powershell
Start-Process .\studio\app\jury.html
py -3.12 -B .\scripts\verify_all.py
```

The dashboards are recorded replay of native QNX evidence, not live controller execution. See [Studio instructions](studio/README.md).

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
- `studio/app/`: offline jury presentation and full engineering dashboard, with checked-in evidence-derived data.
- `studio/replay/`: four full-resolution recorded replay datasets.
- `scripts/demo/`: optional native recovery demonstration and recorded timing-proof launcher.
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

Team contributions: Vikunt Gupta — EVG supervisor, QNX integration, native verification campaign and Studio demonstration; Bhaskar ([@bhaskar-das20](https://github.com/bhaskar-das20)) — JEV optimizer contribution. Existing contributor code and licence notices are retained. These credits describe technical contributions, not a separate ownership agreement.

The final submission is a synthetic-plant research demonstrator, not a road-ready controller. The final video is distributed through the hackathon submission; no unpublished or unapproved media are required to run this repository. See [limitations](docs/RELEASE_STATUS.md).
