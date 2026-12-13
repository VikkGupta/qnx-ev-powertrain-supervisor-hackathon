# QNX deployment and target acceptance (not executed here)

Extract source ZIP to `C:\QNX\EVG_v0.9.4`. Windows CMD:

```bat
cd /d C:\QNX\EVG_v0.9.4
python scripts\verify_package.py
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
scripts\build_qnx_runtime.cmd
echo BUILD_EXIT=%ERRORLEVEL%
```

Require all 17 build targets and exit 0. Verify the current VM IP and host-side reachable IPv4 (`ipconfig`); examples below use the previous VM address 192.168.12.128, replace if changed. Allow UDP 49094 only on the trusted VM network.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/EVG_v0.9.4/bin; df -k /data"
scp -o MACs=hmac-sha2-512 build\qnx\evg_qnx_rt_app build\qnx\test_link_v2 build\qnx\test_measurement build\qnx\test_v0931 qnxuser@192.168.12.128:/data/home/qnxuser/EVG_v0.9.4/bin/
```

Start Python advisor in separate Windows CMD; replace HOST_IP and VM_IP with actual reachable addresses; use a fresh session and fresh log name for every run. No Windows host sudo or qcc needed for this process.

```bat
python integration\jev_udp_adapter.py --v2 --mode adaptive --bind HOST_IP --peer VM_IP --port 49094 --session 9401001 --log qnx_v094_advisor.jsonl
```

QNX shell:

```sh
cd /data/home/qnxuser/EVG_v0.9.4
chmod +x bin/*
./bin/test_v0931
./bin/test_measurement
./bin/test_link_v2
mkdir target_v094_001
uname -a > target_v094_001/target.txt
cksum bin/* > target_v094_001/binaries.txt
./bin/evg_qnx_rt_app --duration-sec 24 --scheduler rr --mode strict --allocation live --jev-v2 --jev-host HOST_IP --jev-port 49094 --jev-session 9401001 --drive 1 --uncertainty 3 --batch-log target_v094_001/batches.csv > target_v094_001/runtime.txt 2>&1
rc=$?; echo $rc; echo $rc > target_v094_001/exit.txt
cat target_v094_001/runtime.txt
```

Require runtime exit 0, 2400 batches, no observed deadline misses, no authority violations, no expired nonzero advised dispatches, ≥90% valid advice coverage for the fault-free link. Record actual timing and all failure logs. Stop Python with Ctrl+C, retrieve target logs with scp and keep advisor log. Repeat with a fresh session using `--drop-after 180 --recover-after 210` and separately kill/restart the HPC process with same session and port while QNX continues. For restart, use fresh advisor log path; v2 sequence follows source ID. Do not mix v1/v2. QNX strict runtime timing is an open gate; Linux host diagnostic runs are not a substitute. Raw long journey traces should be generated offline, not on VM storage.

Linux/WSL functional checks: `python scripts/verify_v094.py`. Offline campaign: `python scripts/run_campaign_v094.py build/recheck094`; audit: `python scripts/check_v094.py build/recheck094 --report build/recheck094/audit.json`. Host UDP: `python scripts/run_live_v094.py build/live094`; host process restart: `python scripts/run_restart_v094.py build/restart094`.
