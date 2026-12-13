# v0.9.3 QNX target acceptance (pending)

No QNX SDP or VM is available in the build environment. Linux host builds and simulation evidence are included. Run the following in Windows CMD, not inside SSH. Extract ZIP to C:\QNX\EVG_v0.9.3.

```bat
cd /d C:\QNX\EVG_v0.9.3
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```

Expect 13 executables; stop if cross-build fails. New source has not yet been cross-compiled on QNX. The normal nominal/live commands are retained; see archived v092 runbook for protocol/host details, substituting v093 paths and fresh session/log names. Dynamic `--drive` is intentionally limited to fixed or optimized; no live dynamic JEV until the v094 interface is designed.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_v0.9.3/bin"
scp -o MACs=hmac-sha2-512 build\qnx\test_v093 build\qnx\evg_qnx_rt_app build\qnx\evg_dynamic_compare qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3/bin/
scp -o MACs=hmac-sha2-512 scripts\target_v093_smoke.sh qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```

QNX shell:

```sh
cd /data/home/qnxuser/EVG_v0.9.3
chmod +x bin/*
df -k .
sh target_v093_smoke.sh target_v093_smoke1
echo SMOKE_EXIT=$?
```

Expected component 171 assertions; nominal 400 batches/4,000 steps, dynamic 1,200 batches/12,000 steps, zero observed missed releases/overruns and negligible roundoff-only authority excess. Dynamic U3 rear coefficient step at model time 8 s. The scheduled 12 s host run ended at net 226.186182636 Wh; compare at equivalent committed step count and state, allow floating point roundoff. Smoke includes no live JEV. Keep any failed or incomplete attempt in separate evidence folder. `--mode strict` stops before expired dispatch; don't claim success for prefix. For full dynamic 24 s offline QNX run, optional:

```sh
mkdir target_v093_offline1
./bin/evg_dynamic_compare 1 3 nominal target_v093_offline1/S01_U3_nominal_obs.csv target_v093_offline1/S01_U3_nominal_out.csv
./bin/evg_dynamic_compare 1 3 oracle target_v093_offline1/S01_U3_oracle_obs.csv target_v093_offline1/S01_U3_oracle_out.csv
```

Allow >=8 MiB storage before optional offline traces. Exit SSH before copying back:

```bat
mkdir evidence\qnx
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3/target_v093_smoke1 evidence\qnx\
```

Use a new folder for retries. No target claims until user returns logs. Original QNX v092 nominal results are historical; they are not v093 results.
