# RVC-01-KA — additive orchestration revision

Purpose: record and gate the manually started single-vCPU keepalive observed in E03.01–03. No EVG source, binary, frozen V6 coordinator, native command, scenario, timer threshold or functional audit was changed. The previous QNX uname fix is retained.

## Deployment
Keep the existing QNX terminal running `on -C 0 -p 1r sh -c 'echo "KEEPALIVE_PID=$$"; while :; do :; done'`. Do not launch a duplicate. Create a fresh profile from the E02 profile, setting keepalive to `enabled-external-cpu0-priority1r-pid-897050` (replace 897050 with actual PID if restarted); `vcpu_ram` must equal `1 vCPU / 1024 MiB`. Use a new campaign, not resume of an earlier non-KA campaign. The worker is external; tooling does not start or stop it.

The runner samples `pidin -p PID` before each native job and after V6 returns, stores stdout, command, status and UTC in per-attempt JSON, requires one matching `proc/boot/sh` thread at `1r` in READY/RUNNING state, and stops on a failed gate. A failed post-check prevents verified reclamation and a passing campaign/job classification; the offline verifier rechecks the sample text. These are endpoint observations, not proof of continuous activity, actual affinity, or shell command identity. The one-vCPU setup and launch command are operator-declared. No hard real-time guarantee is implied.

## Tests
Original 21 jobs' dry-run JSON output byte-identical to the supplied runner. Host suite run on extracted frozen source and native binary files with Python 3.13.5: 27 tests, 23 passed, four historical tests skipped (no private historical archive path supplied). Six new tests exercise profile validation, wrong PID/priority/state, missing/malformed observations, prelaunch gate and postlaunch reclaim inhibition. No SSH or native execution was done here. Rerun tests on the Windows Python 3.12 interpreter.

The original package manifest is saved as `original_package.sha256.json`. The original `verification/` files are historical baseline records, not evidence of this revision. `verification/host-tests-ka.txt` is this revision's host test output. New orchestration identities are recorded by local-check and the campaign.

## Suggested staged campaign
In PowerShell (from the frozen EVG directory), after extracting this package separately:

```powershell
$RVC_KA = 'C:\QNX\RVC-01-KA'
$Profile = Get-Content "$RVC\profile_E02.json" -Raw | ConvertFrom-Json
$Profile.keepalive = 'enabled-external-cpu0-priority1r-pid-897050'
$Profile.load = 'Campaign plus one externally started QNX priority-1r shell keepalive; Studio and recording disabled'
$RunProfileKA = "$RVC_KA\profile_KA.json"
[IO.File]::WriteAllText($RunProfileKA, ($Profile | ConvertTo-Json))
py -3.12 -B -m unittest discover -s "$RVC_KA\tests\release" -v
py -3.12 -B "$RVC_KA\scripts\release\run_rvc01.py" --run --profile "$RunProfileKA" --only R01 R02
```

Check target free space first. Retaining all target traces will eventually exhaust the partition; the existing `--reclaim-verified` mode is optional and explicitly requires consent. It is limited to newly passing trace files after local attempt sealing and matching remote hashes. Never manually delete the E03 or failed campaign traces without verified archival. A selected two-job run is intentionally PARTIAL even if both pass. Later resume only the same KA campaign with identical profile and orchestration.
