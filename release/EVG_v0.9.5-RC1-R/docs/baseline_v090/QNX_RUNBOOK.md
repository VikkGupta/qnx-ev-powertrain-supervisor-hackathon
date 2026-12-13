# QNX SDP 8.0 x86_64 target runbook

Extract to `C:\QNX\EVG_Person_A_v0.9.0`. In Windows CMD (not PowerShell):

```bat
cd /d C:\QNX\EVG_Person_A_v0.9.0
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
where qcc
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```

If any error, stop; do not run old binaries. The current assistant environment has no qcc or connected QNX VM, so these commands are provided for execution and not a claim that the cross-build has passed.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_Person_A_v0.9.0/bin"
scp -o MACs=hmac-sha2-512 build\qnx\test_energy_v090 build\qnx\test_reference_vectors build\qnx\test_guardian build\qnx\test_guardian_time build\qnx\test_dispatch build\qnx\test_schedule_math build\qnx\evg_energy_compare build\qnx\evg_qnx_rt_app qnxuser@192.168.12.128:/data/home/qnxuser/EVG_Person_A_v0.9.0/bin/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```

On QNX shell:

```sh
cd /data/home/qnxuser/EVG_Person_A_v0.9.0
chmod +x bin/*
./bin/test_energy_v090; echo ENERGY_EXIT=$?
./bin/test_reference_vectors; echo VECTOR_EXIT=$?
./bin/test_guardian; echo GUARD_EXIT=$?
./bin/test_guardian_time; echo TIME_EXIT=$?
./bin/test_dispatch; echo DISPATCH_EXIT=$?
./bin/test_schedule_math; echo SCHEDULE_EXIT=$?
```

Stop if any test fails. Expected native assertions on host: 35 + 145 + 39 + 18 + 23 + 62. Run separately, not concurrently. Optional offline paired model demo (verify free disk first):

```sh
df -k .
./bin/evg_energy_compare paired_qnx.csv; echo OFFLINE_EXIT=$?
./bin/evg_qnx_rt_app --duration-sec 2 --scheduler rr --mode diagnostic; echo RT_EXIT=$?
./bin/evg_qnx_rt_app --duration-sec 5 --scheduler rr --mode strict; echo STRICT_EXIT=$?
```

The scheduled application is fixed 50/75 Nm request with inherited Guardian and deadline gate; it is NOT live JEV. Runtime exit 2 indicates timing acceptance failure (diagnostic/strict rules as inherited). If scheduler setup fails, inspect target privilege/priority configuration; do not disable real-time safeguards to get a pass. Inspect committed ticks against energy steps and reported energy totals. Record full console output, exact binaries, config hash and target environment. A successful smoke is not full timing or fault acceptance. Retrieve `paired_qnx.csv` using SCP if needed. Old v0.8.3 full campaign must be run independently from the original baseline, not this new energy candidate.
