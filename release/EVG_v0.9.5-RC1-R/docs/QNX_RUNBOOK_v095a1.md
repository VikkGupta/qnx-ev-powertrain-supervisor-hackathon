# v0.9.5-A1 QNX target runbook — candidate, NOT QNX verified

Frozen v0.9.4 plant/Guardian/allocator/UDP/JEV. Default POSIX, inherited priority, QNX default RR. A1 adds timer modes and separate optional timing CSV. No changes to the 60 s cap. Use a disposable development VM, not a real vehicle. Native API reference: https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html . HRT requests use the same two-call pattern as the successfully compiled standalone probe. No claim of exact 10 us wake-up precision.

## Windows CMD (after extracting to C:\QNX\EVG_v0.9.5-A1)

```cmd
cd /d C:\QNX\EVG_v0.9.5-A1
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
python scripts\build.py --qnx
echo BUILD_EXIT=%ERRORLEVEL%
```
Stop if build fails. Expected 18 named executable targets (including new `test_runtime_timer`). No SDK in authoring environment, so this is the first actual native build. Deploy to fresh directory; do not overwrite v0.9.4.

```cmd
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_v095_A1"
scp -r -o MACs=hmac-sha2-512 build\qnx qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v095_A1/
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128
```

## Normal QNX shell — functional smoke and permission denial

```sh
cd /data/home/qnxuser/EVG_v095_A1
chmod +x qnx/*
./qnx/test_runtime_timer
./qnx/test_v0931
./qnx/test_link_v2
./qnx/test_measurement
mkdir smoke01
on -p 20f ./qnx/evg_qnx_rt_app --duration-sec 24 --scheduler fifo --priority 20 --timer posix --mode strict --allocation optimized --drive 1 --uncertainty 3 --batch-log smoke01/POSIX_batches.csv --timing-log smoke01/POSIX_timing.csv > smoke01/POSIX.txt 2>&1
echo "EXIT=$?"
cat smoke01/POSIX.txt
on -p 20f ./qnx/evg_qnx_rt_app --duration-sec 24 --scheduler fifo --priority 20 --timer qnx-hrt --mode strict --allocation optimized --drive 1 --uncertainty 3 > smoke01/HRT_denied.txt 2>&1
echo "EXIT=$?"
cat smoke01/HRT_denied.txt
```
Expected denial BEFORE `Starting ... OS cycles` (unless ability already authorized). Never silently fall back. If permission denied due to scheduler rather than timer, distinguish the error. Stop on any unexpected failure; keep all output.

## Authorized HRT comparison — admin console

Use authorized administrator access as demonstrated earlier. Inspect source and verify the binary against your reviewed cross-build before allowing abilities. Do not execute a root launcher pointing at an executable in a user-writable directory. Create a fresh root-controlled path, with no user-writable ancestors (verify `/data` first; if unsuitable use another administrator-controlled location). Do not use globally writable directories. These are development-VM instructions, not a production security policy. The binary itself rejects root real/effective UID for HRT.

```sh
su -
id
ls -ld /data
mkdir /data/evg_a1_admin
chmod 755 /data/evg_a1_admin
cp /data/home/qnxuser/EVG_v095_A1/qnx/evg_qnx_rt_app /data/evg_a1_admin/evg_qnx_rt_app
chown 0:0 /data/evg_a1_admin/evg_qnx_rt_app
chmod 755 /data/evg_a1_admin/evg_qnx_rt_app
cmp /data/home/qnxuser/EVG_v095_A1/qnx/evg_qnx_rt_app /data/evg_a1_admin/evg_qnx_rt_app
ls -ld /data/evg_a1_admin /data/evg_a1_admin/evg_qnx_rt_app
```
Confirm protected path and binary digest independently against cross-build (e.g. SHA-256 if available, or copy back and hash on Windows). Stop if mismatch. No permanent grant to account; the launcher sets an ability for this process. `inherit` is used because the tested launcher requires survival of exec; binary does not spawn children. We have not audited all other abilities; do not claim only one ability exists. No global clock/security changes. Use unique output directory; root log redirection is in a root-owned parent; nonroot app writes only its own subfolder.

```sh
cd /data/evg_a1_admin
mkdir campaign01
chmod 755 campaign01
for mode in posix qnx-native qnx-hrt; do
  mkdir "campaign01/$mode"
  chown 1000:1000 "campaign01/$mode"
  on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p 20f ./evg_qnx_rt_app --duration-sec 24 --scheduler fifo --priority 20 --timer "$mode" --mode strict --allocation optimized --drive 1 --uncertainty 3 --batch-log "campaign01/$mode/batches.csv" --timing-log "campaign01/$mode/timing.csv" > "campaign01/$mode.txt" 2>&1
  echo "$?" > "campaign01/$mode.exit"
  cat "campaign01/$mode.exit" "campaign01/$mode.txt"
done
```
All modes use identical scoped launcher and FIFO20. Default HRT tolerance = 10000 ns; explicit `--timer-tolerance-ns 10000` is equivalent and only valid for HRT. Validate uid/euid/gid/egid, scheduler, accepted tolerance, runtime report, batch/trace count. This is initial screening only. Native-default may fail. Do not replace/erase failures. Repeat at least five balanced/rotated blocks before promotion, using fresh campaign folders and rotating order (POSIX/native/HRT, HRT/POSIX/native, native/HRT/POSIX etc). Run RR10/RR20 comparisons separately if needed; affinity via tested `on -C`, no claim of exclusive CPU or verified mask. Record VM/host load and configuration. Do not run these cases simultaneously.

## Live JEV (separate Windows CMD)

Use a new session and output filename every run. Example:

```cmd
cd /d C:\QNX\EVG_v0.9.5-A1
python -u integration\jev_udp_adapter.py --v2 --mode adaptive --bind 192.168.12.1 --peer 192.168.12.128 --port 49094 --session 9501001 --log a1_live_9501001.jsonl
```

In authorized QNX admin shell after creating protected binary as above:

```sh
cd /data/evg_a1_admin
mkdir live01
chown 1000:1000 live01
on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p 20f ./evg_qnx_rt_app --duration-sec 24 --scheduler fifo --priority 20 --timer qnx-hrt --mode strict --allocation live --jev-v2 --jev-host 192.168.12.1 --jev-port 49094 --jev-session 9501001 --drive 1 --uncertainty 3 --batch-log live01/batches.csv --timing-log live01/timing.csv > live01.txt 2>&1
echo "$?" > live01.exit
cat live01.exit live01.txt
```
Repeat with `--timer posix`, separate folder/session/advisor log, then dropout and load experiments after baseline passes. `exit` to leave administrator shell. Preserve root logs and nonroot CSVs. No change to UDP v2 or advisor flags. Run actual JEV process restart later in A5; not done here.

## Retrieve and audit on Windows

```cmd
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/evg_a1_admin/campaign01 .
scp -r -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/evg_a1_admin/live01 .
scp -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/evg_a1_admin/live01.txt .
scp -o MACs=hmac-sha2-512 qnxuser@192.168.12.128:/data/evg_a1_admin/live01.exit .
python scripts\check_timing_v095a1.py campaign01\posix\timing.csv campaign01\posix\batches.csv --expected 2400 --report campaign01\posix_audit.json
python scripts\check_timing_v095a1.py campaign01\qnx-hrt\timing.csv campaign01\qnx-hrt\batches.csv --expected 2400 --baseline-batches campaign01\posix\batches.csv --report campaign01\hrt_audit.json
python scripts\check_timing_v095a1.py live01\timing.csv live01\batches.csv --expected 2400 --report live01\audit.json
```
Inspect exits even if CSV audit passes. Audit rejects incomplete rows, late gate/end times, early wake, sequence errors and trace mismatches. It is not a full authority/physical oracle or actual hardware dispatch observation. Report per-run mean/p99/p99.9/max release and response latency and failures; at least five controlled comparisons and >=20% median per-run mean and P99 improvement, zero observed strict violations and physical regression for HRT promotion. POSIX remains default regardless until review. HRT is optional if promotion not achieved.
