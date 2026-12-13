# QNX target smoke — v0.9.3.1

Extract EVG_v0931.zip into C:\QNX. Use Windows CMD, not QNX shell, for these commands.

```bat
cd /d C:\QNX\EVG_v0.9.3.1
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```

Require 15 cross-builds and BUILD_EXIT=0. Transfer just the required binaries and smoke script; check storage first.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_v0.9.3.1/bin; df -k /data"
scp -o MACs=hmac-sha2-512 build\qnx\test_v0931 build\qnx\evg_qnx_rt_app build\qnx\evg_journey_compare qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3.1/bin/
scp -o MACs=hmac-sha2-512 scripts\target_v0931_smoke.sh qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3.1/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```

Inside QNX shell (ensure at least 5 MiB free, use fresh evidence directory):

```sh
cd /data/home/qnxuser/EVG_v0.9.3.1
chmod +x bin/*
df -k .
sh target_v0931_smoke.sh target_v0931_smoke1
echo SMOKE_EXIT=$?
exit
```

Require `SMOKE_EXIT=0`, new component test, nominal 400 batches and extended 4500 batches, no observed missed releases/overruns. S12 U3 at 36 s is covered. On failure retain evidence, do not overwrite. Full 600 s offline traces are not intended for QNX VM storage or scheduled runtime.

Windows CMD:

```bat
mkdir evidence\qnx
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.3.1/target_v0931_smoke1 evidence\qnx\
```

Host-only: `python scripts/build.py` on Linux/WSL, `python scripts/run_v0931.py build/recheck_v0931`, `python scripts/check_v0931.py build/recheck_v0931 --report build/recheck_v0931/audit.json`. For portable offline build use `--offline`. Do not use the inherited old `run_jev_offline.py` on new journey IDs (its expected count is 480).
