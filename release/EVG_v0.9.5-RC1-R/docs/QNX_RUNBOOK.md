# QNX target verification v0.9.1
Intended target: QNX SDP 8.0 x86_64 VM, qnxuser@192.168.12.128 (user's known configuration; adjust if changed). Host package was tested on Linux only. Do not replace v0.9.0. No qcc available in build container.

## Windows CMD
Extract into C:\QNX\EVG_Person_A_v0.9.1. Run:
```
cd /d C:\QNX\EVG_Person_A_v0.9.1
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
where qcc
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```
Stop if build fails. Ensure target directory exists before SCP:
```
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_Person_A_v0.9.1/bin && ls -ld /data/home/qnxuser/EVG_Person_A_v0.9.1/bin"
scp -o MACs=hmac-sha2-512 build\qnx\test_energy_v090 build\qnx\test_reference_vectors build\qnx\test_guardian build\qnx\test_guardian_time build\qnx\test_dispatch build\qnx\test_schedule_math build\qnx\test_allocation build\qnx\evg_energy_compare build\qnx\evg_allocation_compare build\qnx\evg_qnx_rt_app qnxuser@192.168.12.128:/data/home/qnxuser/EVG_Person_A_v0.9.1/bin/
scp -o MACs=hmac-sha2-512 scripts\target_verify.sh qnxuser@192.168.12.128:/data/home/qnxuser/EVG_Person_A_v0.9.1/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```
## QNX shell
```
cd /data/home/qnxuser/EVG_Person_A_v0.9.1
ls -lh bin
chmod +x bin/*
df -k .
sh target_verify.sh target_v091_run1
echo CAMPAIGN_EXIT=$?
```
Use a new name for a repeat. Ensure enough disk space (CSV files about 3.5 MB plus small logs; allow >=10 MB free). Campaign records target uname, POSIX executable cksum, component exits, offline comparator and strict fixed/optimized/transition (4 s each), diagnostic transition (8 s). Component or offline failure blocks runtime; scheduled failures are retained and other windows are still attempted. Script exit zero alone does not establish timing acceptance: inspect completed batches/steps, misses, skips, overruns and authority summary. No claimed QNX verification until execution. Existing v0.9.0 target evidence is not substituted.

## Retrieve evidence
Exit SSH, then in CMD:
```
mkdir evidence\qnx
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_Person_A_v0.9.1/target_v091_run1 evidence\qnx\
python scripts\check_allocation_trace.py evidence\qnx\target_v091_run1\paired_v091.csv evidence\qnx\target_v091_run1\transition_v091.csv
```
Expected component total 363 assertions; expected offline 4000/4000 paired steps and 4000 transition steps, fallback 200/bad 100, matching within independent checker tolerances. Strict each 400 batches/4000 steps with zero skips/misses/overruns; diagnostic transition 800 batches/8000 steps with zero skips/misses/overruns. Inspect fallback counts in transition (200/100 and 400/200 respectively) if full window executes. Keep every failure and prefix. Scheduled windows with unequal steps are not valid energy comparisons. Send status.csv and all logs/CSV for review. No target load or live integration tested by this campaign.
