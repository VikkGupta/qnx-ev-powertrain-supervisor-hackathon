# RC1-R — Windows + QNX instructions

**Status:** source/host candidate, NOT native QNX accepted. The strict 10 ms deadline, 100 ms lease, A2 plant and RC1-IV Python algorithms are retained. The QNX SDP must be available locally; Linux binaries are not QNX binaries. Do not overwrite A2 or RC1-IV. The old A2_Test_Pack is superseded for RC1-R tests by `scripts/rc1r/target_tests.py`.

## 1. Windows: verify and compile

Extract the package to `C:\QNX\EVG_v0.9.5-RC1-R`. Open the **QNX SDP command window on Windows** (the same environment used to build A1). Run these commands separately:

```bat
cd /d C:\QNX\EVG_v0.9.5-RC1-R
python scripts\verify_package.py
where qcc
python scripts\build.py --qnx --runtime-variants
```

Expected: all original manifest files match; 20 `BUILT` messages; `build\qnx\BUILD_SHA256.json` after successful completion. If `where qcc` fails, open your configured SDP environment first. Never deploy from a failed build or use `build\host` for QNX.

Three distinct executable names are intentional:

- `evg_qnx_rt_app`: release, max 60 seconds.
- `evg_qnx_rt_app_endurance`: capacity-only change, max 600 seconds. Individual drive duration limits still apply (S01–S06 24 s, S12 180 s, S09/S10 300 s, S13 600 s).
- `evg_qnx_rt_app_wake_test`: 60 s capacity with a test-only 20 ms real sleep after the 101st release. Never use as release application.

## 2. Windows: upload into writable staging directory

Use Windows CMD. The destination below is in `qnxuser`'s home, not the protected executable directory. If this account differs, adjust paths and identity consistently.

```bat
ssh -o MACs=hmac-sha2-512 qnxuser@192.168.12.128 "mkdir -p /data/home/qnxuser/RC1R_upload"
scp -o MACs=hmac-sha2-512 build\qnx\evg_qnx_rt_app build\qnx\evg_qnx_rt_app_endurance build\qnx\evg_qnx_rt_app_wake_test build\qnx\test_link_v2 build\qnx\test_runtime_timer build\qnx\test_v0931 build\qnx\test_measurement build\qnx\BUILD_SHA256.json qnxuser@192.168.12.128:/data/home/qnxuser/RC1R_upload/
```

Keep the original `build\qnx\BUILD_SHA256.json`. The test coordinator copies this local record into each evidence directory. This is local build provenance, not a cryptographic proof of remote executable identity.

## 3. QNX terminal: install into a NEW protected directory

On the **QNX terminal**, use `su -` if not root, then `id`. Confirm UID 0. If `/data/evg_rc1r_admin` already exists from a previous installation, stop and inspect before overwriting.

```sh
mkdir /data/evg_rc1r_admin
chown 0:0 /data/evg_rc1r_admin
chmod 755 /data/evg_rc1r_admin
cd /data/home/qnxuser/RC1R_upload
cp evg_qnx_rt_app evg_qnx_rt_app_endurance evg_qnx_rt_app_wake_test test_link_v2 test_runtime_timer test_v0931 test_measurement BUILD_SHA256.json /data/evg_rc1r_admin/
cd /data/evg_rc1r_admin
chown 0:0 evg_qnx_rt_app evg_qnx_rt_app_endurance evg_qnx_rt_app_wake_test test_link_v2 test_runtime_timer test_v0931 test_measurement BUILD_SHA256.json
chmod 755 evg_qnx_rt_app evg_qnx_rt_app_endurance evg_qnx_rt_app_wake_test test_link_v2 test_runtime_timer test_v0931 test_measurement
chmod 644 BUILD_SHA256.json
cmp evg_qnx_rt_app /data/home/qnxuser/RC1R_upload/evg_qnx_rt_app && cmp evg_qnx_rt_app_endurance /data/home/qnxuser/RC1R_upload/evg_qnx_rt_app_endurance && cmp evg_qnx_rt_app_wake_test /data/home/qnxuser/RC1R_upload/evg_qnx_rt_app_wake_test && echo COPY_MATCH
ls -l
```

`cmp` validates protected copy versus staging bytes. Verify permissions, and keep the staging manifest. Runtime launch is performed from the protected directory as uid/gid 1000 with scoped HRT ability, not as root. The coordinator uses the existing `on -u 1000:1000 -A nonroot,allow,inherit,high_resolution_timer -p 20f` launcher. Do not broaden abilities or use elevated Windows permissions to bypass target policy.

## 4. QNX terminal: execute native tests first

```sh
cd /data/evg_rc1r_admin
./test_link_v2
./test_runtime_timer
./test_v0931
./test_measurement
```

Expected link v2 52/52, timer 24/24 (mock service tests), v0931 19796 assertions and measurement 7/7. Stop if any test returns nonzero. Share logs before target experiments. Native execution has not occurred in the assistant's environment.

## 5. Windows CMD + QNX root: run ONE test at a time

Windows CMD (not QNX):

```bat
cd /d C:\QNX\EVG_v0.9.5-RC1-R
python scripts\rc1r\target_tests.py S24
```

Copy the generated command into the QNX root terminal. S24 is standalone, so it does not display LISTEN. When the QNX command finishes and prints `EXIT=...`, press Enter in Windows to collect the evidence. The coordinator asks for the `qnxuser` SSH password as needed. It saves results under `RC1R_target_evidence\<unique_run>`.

For live tests, wait for Windows to print LISTEN before pasting the generated QNX command. Do not paste the Windows Python command into QNX. Do not reuse session IDs or overwrite evidence. The coordinator starts and stops the advisor and defaults to `--optimizer fast`. The original optimizer remains explicitly selectable. A nonzero target exit is a failure unless the specific intentional T05 oracle verifies the exact injected stop. Keep all failed runs.

Run sequentially, reviewing results between tests:

| Order | Windows command after `python scripts\rc1r\target_tests.py` | What it checks |
|---|---|---|
| 1 | `S24` | 24 s standalone HRT |
| 2 | `N24 --optimizer reference` | 24 s normal live reference |
| 3 | `N24 --optimizer fast` | 24 s normal live fast |
| 4 | `T02` | actual kill at ~10 model seconds, fresh process after 1.5 s offline, same session |
| 5 | `T01` | 60 withheld replies, fallback and fresh recovery |
| 6 | `T09` | sparse valid packets, near-expiry selection rejection, no additional torque shortfall |
| 7 | `T05` | deliberate late wake in separate binary, expected controlled stop at slot 101 |
| 8 | `T07` | physically binding split constraints |
| 9 | `T08` | 60 s normal live, repeat three times |
| 10 | `L60S` | 60 s endurance capacity regression |
| 11 | `L180` | 180 s S12 |
| 12 | `L300H` | 300 s S09 highway |
| 13 | `L300M` | 300 s S10 mountain |
| 14 | `L300R` | 300 s S10 restart at ~120 s |
| 15 | `L600S` | 600 s standalone S13 |
| 16 | `L600` | 600 s distributed S13 |

Additional packet and measurement fault tests (run individually):

```bat
python scripts\rc1r\target_tests.py T04 --variant wrong-session
python scripts\rc1r\target_tests.py T04d
python scripts\rc1r\target_tests.py T06 --variant M2
```

T04 variants: wrong-session, bad-beta, replay, stale, unknown-source, wrong-version, bad-hash, oversize, nan-beta, inf-beta, bad-status, truncated. T06 variants: M2, M4, M7, M8, M9, M10. These individual variants have not all been executed on the final RC1-R host/target. T04/T04d/T07/T09 use a test peer instead of the operational optimizer. T09 may fail the coverage gate if no near-expiry branch occurs under a particular clock phase; that is incomplete exercise, not proof the fix is defective. Do not change timestamps or TTL to obtain a pass.

If a target run stops early, still press Enter when prompted and collect all evidence. `expired_steps` is retained for compatibility but means committed lease-gate inhibitions in batches; runtime summary counts gate invocations, including a possible uncommitted step. It is not a count of expired nonzero actuation. The new `RC1 lease summary` separates `horizon_rejects`, `lease_gate_inhibits`, and `lease_nonzero_attempts` (nonzero command after a failed gate, stopped before plant call). The timestamp audit independently checks selected leases cover the whole slot and rejected candidates really were fresh-now/expired-at-horizon. These are sampled software-in-loop checks, not proof of atomic gate-to-actuator timing.

### Re-audit downloaded target evidence

```bat
python scripts\rc1r\target_tests.py audit --directory RC1R_target_evidence\YOUR_RUN_FOLDER
```

Replace `YOUR_RUN_FOLDER` with the actual directory name. Upload the entire directory as a ZIP including `meta.json`, `runtime.txt`, `exit.txt`, `batches.csv`, `timing.csv`, `audit.json`, advisor logs, peer logs and local build manifest. For QNX target acceptance the auditor requires HRT authorization and UID/GID 1000. Host results cannot substitute for this.
