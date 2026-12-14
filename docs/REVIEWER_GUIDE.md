# Reviewer guide — frozen RC1-R

## Evidence at a glance

The validated deployment uses Windows-hosted JEV (Python) and native EVG (C) in a QNX 8.0 x86_64 VMware guest. The R03 and R08 runtime reports record UID/EUID/GID/EGID 1000, SCHED_FIFO priority 22, qnx-hrt and a 10 ms control period. The UDP interface carries advice, not direct actuator commands. The plant is simulated, with ten 1 ms steps per completed control batch.

| Test | Recorded outcome |
|---|---|
| R01/R02 | Matched 24 s scenarios; 590.222785 vs 588.910532 Wh net chemical energy; equal delivered wheel energy (506.515160 Wh) |
| R03 | Advisor process restart; 2,400 cycles, 167 batches without advice, zero shortfall steps, 2.110060 ms maximum observed response |
| R04.01–R04.12 | Twelve invalid-advice fault cases |
| R05 | Lease/horizon rejection |
| R06 | Constraint enforcement, including intentional demand shortfall |
| R07 | Expected stop at slot 101; 100 completed cycles, no commit of late slot |
| R08 | 18,000 cycles, 8.999857 ms maximum observed schedule-to-completion response, 1.000143 ms minimum observed margin |
| R09/R10 | Measurement fault and advisor dropout |

All 21 recorded verdicts passed (20 full-duration runs and one expected stop). See [full matrix](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/metrics.csv), [R03 runtime](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/runs/R03/runtime.txt), [R08 runtime](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/runs/R08/runtime.txt), and [limitations](RELEASE_STATUS.md).

## Reproduction levels

1. Open `studio/app/jury.html` locally in a browser for recorded replay.
2. From the repository root, run `python -B scripts/verify_all.py` with Python 3.12. This checks published hashes and selected raw metrics, reproduces dashboard data, and recomputes recorded R08 timing. No QNX installation required.
3. With a configured QNX SDP environment, `python -B scripts/verify_all.py --build-qnx` additionally invokes the existing cross-build in a temporary copy. It does not replace pinned binaries, deploy or rerun native cases. This optional mode requires local QNX SDP verification.
4. For new native runs, use the [frozen runbook](../release/EVG_v0.9.5-RC1-R/START_HERE_RC1R.md), [campaign instructions](../release/RVC-01-KA/README.md) and [demo launcher](../scripts/demo/Run_QNX_Recovery_Demo.py). The full matrix requests 641 s of execution, excluding setup.

SHA-256 manifests support integrity checking against the published reference, not authenticated tamper-proof logging. Public evidence is a selected extract, not the full private custody archive. Application timing records are not kernel-event traces. No native MsgSend/MsgReceive, same-target Python deployment, enforced custom security policy, priority-inversion proof or ASIL certification is claimed.
