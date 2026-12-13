# v0.9.2 QNX target runbook (unexecuted target instructions)

Extract into C:\QNX\EVG_v0.9.2. Open Windows CMD:

```bat
cd /d C:\QNX\EVG_v0.9.2
python scripts\verify_package.py
python integration\check_model_parity.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```

Expect 11 target executables; stop if cross-build fails. QNX links libsocket (-lsocket); actual SDP build must confirm. `python integration/check_model_parity.py` uses standard library. Native C build here was Linux POSIX GCC; do not use Windows-native GCC for POSIX socket application. No Python on QNX needed.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_v0.9.2/bin && ls -ld /data/home/qnxuser/EVG_v0.9.2/bin"
scp -o MACs=hmac-sha2-512 build\qnx\test_energy_v090 build\qnx\test_reference_vectors build\qnx\test_guardian build\qnx\test_guardian_time build\qnx\test_dispatch build\qnx\test_schedule_math build\qnx\test_allocation build\qnx\test_link build\qnx\evg_energy_compare build\qnx\evg_allocation_compare build\qnx\evg_qnx_rt_app qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.2/bin/
scp -o MACs=hmac-sha2-512 scripts\target_verify.sh qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.2/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```

QNX shell:

```sh
cd /data/home/qnxuser/EVG_v0.9.2
chmod +x bin/*
df -k .
sh target_verify.sh target_v092_components_run1
echo COMPONENT_CAMPAIGN_EXIT=$?
mkdir target_v092_live_run1
./bin/evg_qnx_rt_app --duration-sec 4 --scheduler rr --mode strict --allocation fixed --batch-log target_v092_live_run1/fixed.csv > target_v092_live_run1/fixed.txt 2>&1
echo FIXED_EXIT=$?
cat target_v092_live_run1/fixed.txt
```

Allow >=10 MB free disk space. Eight suites total 401 assertions; component campaign also reruns offline allocation plus v091 fixed/optimized/transition runtime. Keep errors/partial runs; rerun into new directory, never overwrite. Target is PASS only if all exit codes and applicable checks pass. Confirm actual QNX IP, host-side VMware adapter IPv4 (`ipconfig` in Windows CMD, look for VMware Network Adapter VMnet8, or actual host-only adapter). Do not assume it ends in .1. If using different VM network, choose the reachable interface. Allow inbound UDP port 49092 only on that isolated host adapter/from QNX VM if Windows Firewall blocks; do not disable firewall globally. Use a new random session for each trial, generated on Windows:

```bat
python -c "import secrets; print(secrets.randbits(63) or 1)"
```

In SECOND Windows CMD from package root, set `HOST_IP` to actual host adapter address and `SESSION` to generated decimal (example placeholders must be replaced). Start Python first, wait for LISTEN. Create log folder once:

```bat
mkdir evidence\qnx
set HOST_IP=REPLACE_WITH_HOST_VMWARE_IPV4
set SESSION=REPLACE_WITH_NEW_DECIMAL_SESSION
python integration\jev_udp_adapter.py --bind %HOST_IP% --peer 192.168.12.128 --session %SESSION% --port 49092 --mode jev --log evidence\qnx\jev_run1.jsonl
```

In QNX SSH terminal (replace both placeholders with same host IP/session), run:

```sh
./bin/evg_qnx_rt_app --duration-sec 4 --scheduler rr --mode strict --allocation live --jev-host HOST_IP --jev-session SESSION --batch-log target_v092_live_run1/jev.csv > target_v092_live_run1/jev.txt 2>&1
echo JEV_EXIT=$?
cat target_v092_live_run1/jev.txt
```

Stop Python with Ctrl+C after run. Success requires JEV `accepted>0`, >=90% advised steps on nominal window, all 400 cycles / 4000 steps, no missed slots/deadlines/overruns, no authority excess, no trace discrepancies. If no accepted advice: check same session/hash/IP, LISTEN output, firewall, and host JSONL. Do not label fallback-only run live success. For initial bring-up use `--mode reference` in Python and fresh session/log/target filenames; that is communication-only, not JEV. For reply-loss test start actual Python with `--drop-after 10` plus fresh session/log; repeat QNX live run with separate drop.csv/drop.txt, expect valid advice then fallback. For replay/format/burst lab test, start `python integration\fault_peer.py --bind %HOST_IP% --peer 192.168.12.128 --session %SESSION% --log evidence\qnx\fault.jsonl --duration-sec 30` with fresh session, then QNX live run 2s and separate fault files. Expect exactly one valid acceptance, rejected>0, budget_hits>0, eventual fallback. Use no-peer live run to verify fallback with no JEV server; expect accepted=0. All cases retain exits, no hard RT claim.

Retrieve from Windows CMD after exiting QNX:

```bat
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.2/target_v092_components_run1 evidence\qnx\
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.2/target_v092_live_run1 evidence\qnx\
python integration\check_live_trace.py evidence\qnx\target_v092_live_run1\jev.csv --advisor-log evidence\qnx\jev_run1.jsonl --fixed evidence\qnx\target_v092_live_run1\fixed.csv --require-live --expected-batches 400 --min-advised-fraction .9 --require-equivalent
```

For drop, run same checker on drop.csv and drop advisor JSONL, use `--require-live --require-drop --expected-batches 400` without equivalent flag. Audit batch trace only; per-invocation gate timing evidence and loaded target testing open. Retain all CSV, JSONL, output and exit codes. Optimizer mean/max reported by checker; target 20 ms budget. Compare energy only if equivalent performance and complete successful runs. If first baseline misses slots, record separate fixed retry and its exit, do not overwrite. v0.9.2 source not yet published on GitHub.
