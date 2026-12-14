# Local native acceptance checklist (author/reviewer)

Do not publish this package as native-validated until you have collected the results below. Keep all generated binaries and CSVs outside the Git working tree. This exercise runs only the new teaching software, not RC1-R.

## 1. Extract and check in a clean clone

```powershell
cd C:\QNX\EVG_JEV_Jury_Test
Expand-Archive -Path "$env:USERPROFILE\Downloads\EVG_JEV_Simple_Codelab.zip" -DestinationPath (Get-Location).Path
py -3.12 -B .\codelab\verify_codelab.py
py -3.12 -B .\scripts\verify_all.py
git status --short
```

Expected: only `?? codelab/` is new. No tracked changes. The ZIP contains `codelab/` only; no existing files should be replaced. If the directory already exists, use a fresh clone or review changes before extracting.

## 2. Compile (QNX SDP CMD)

```bat
cd /d C:\QNX\EVG_JEV_Jury_Test
qcc -V
py -3.12 -B codelab\tools\build.py --qnx --out C:\QNX\Codelab_Build_01
```

Expect three `BUILT` messages. Build success is not runtime verification. Copy the three executables using the tutorial's SCP instructions; they are named `hello`, `periodic`, `supervisor`. Do not overwrite any frozen binaries. Use a fresh target folder and fresh trace names.

## 3. Native gate

| Test | Required outcome |
|---|---|
| Hello | Native QNX message; exit 0 |
| Periodic | 100 samples; 0 deadline violations; exit 0 under the recorded configuration |
| Fallback | 100/100 commits; 100 fallback; 30/30 Nm; exit 0; auditor PASS |
| Recovery | 1,500/1,500 commits; real advisor process kill and restart logged; ordered 75% → expiry → invalid traffic → 25% observed; limit 60 Nm; exit 0; auditor PASS |
| Expected late stop | 20 rows; 19 commits; slot 20 STOP_WAKE; exit 2; auditor PASS |
| Original release | Existing public verification PASS before/after; only additive codelab directory |

Use `uname -a`, `id`, actual `READY` lines, terminal exit codes and audit results to record configuration and outcomes. If any test fails, preserve traces and report failure; do not weaken the deadline. The default examples use standard scheduling and timer. If you elect to use authorized `--fifo 22 --hrt`, report the actual configuration and ensure the result is from that run.

## 4. Evidence to send back

Send the compiler transcript, target terminal transcript (including `echo $?` immediately after each command), advisor process transcript, three CSVs and three audit outputs. Include `git status --short` and the final original verifier result. Avoid credentials and private paths in any public transcript. A subsequent publication decision must identify which native results passed and which remain untested.
