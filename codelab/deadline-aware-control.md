# Build, Break and Verify: Deadline-Aware Control on QNX 8.0

Intermediate | C and Python | x86_64 QNX 8.0 | 45–60 min once the environment is installed

## 0. What you will build (3 min)

Start with a native C program. Add an absolute 10 ms periodic release schedule and instrumentation. Then introduce a Python advisor on your development host. The advisor suggests a front/rear split, but the QNX process determines the permitted output. You will deliberately break communication, restore it, inject a late release and examine the actual evidence with a separate Python auditor.

![Teaching architecture](assets/architecture.svg)

Requirements for this toy system (not the EVG production-demonstrator requirements):

| ID | Contract |
|---|---|
| LAB-1 | Nominal releases occur at an absolute 10 ms interval. |
| LAB-2 | Receive at most eight UDP datagrams per cycle; do not block waiting for advice. |
| LAB-3 | Accept exactly `A1 n`, where n is a canonical decimal integer from 0 to 100. Advice expires at a receiver-local age of 100 ms. Invalid packets do not renew it. |
| LAB-4 | Demand is fixed at 80 Nm. Total simulated output is the smaller of demand and configured limit (0–100 Nm). Local fallback splits 50/50. With valid advice the integer front torque is floor(total × share / 100); rear receives the remainder. |
| LAB-5 | If wake or pre-commit gate is at or beyond release + 10 ms, record an uncommitted stop and exit 2. Other faults exit 1. |
| LAB-6 | Preserve original evidence; write a new CSV per run. Independently check all rows, timestamp order, freshness, constraints and expected outcome. |

This is an instructional simulated-output record, not a physical actuator driver. The gate timestamp is taken just before writing the in-memory output record; it is not an atomic time check and actuator commit. The controller does not promise a worst-case bound. UDP is deliberately simple and unauthenticated; a queued/replayed datagram could appear fresh at receive time. Do not expose this port to untrusted networks or use this protocol in a vehicle.

## 1. Prepare your workspace (8 min)

You need Git, Python 3.12, an installed and licensed QNX SDP 8.0, a running x86_64 QNX target (VM or compatible hardware) with SSH access and a private host-to-target network. The examples below use Windows CMD for cross-compilation, PowerShell for the host advisor, and a QNX shell for native execution. Substitute your own target IP and username. The documented EVG VM uses `192.168.12.128` and `qnxuser`; these are examples, not required addresses.

Install and configure QNX using its [developer resources](https://www.qnx.com/developers/) and [official codelabs](https://qnx.github.io/codelabs/). The tutorial does not include the SDK or OS image. Open the initialized QNX SDP command window (on a typical Windows installation, `call "%USERPROFILE%\qnx800\qnxsdp-env.bat"` in CMD).

**Windows CMD:**

```bat
git clone https://github.com/VikkGupta/qnx-ev-powertrain-supervisor-hackathon.git
cd qnx-ev-powertrain-supervisor-hackathon
where qcc
qcc -V
py -3.12 --version
```

If already working in a fresh clone, do not clone again. Verify `gcc_ntox86_64` appears in the compiler target list. Set these variables in the same CMD window, substituting your own values:

```bat
set TARGET=192.168.12.128
set LOGIN=qnxuser@%TARGET%
set LABOUT=C:\QNX\Codelab_Build_01
ssh -o MACs=hmac-sha2-256 %LOGIN% "uname -a; id; mkdir -p evg_codelab_01"
```

Check that the reported target is QNX 8.0 x86_64 and the login is a non-root user. The directory is relative to that user's SSH home. Use a new directory suffix for repeated runs if files already exist. Never deploy into the frozen EVG directory. If SSH fails, resolve VM networking, host-key trust and the account configuration first. Never disable host-key verification.

## 2. Build your first native C program (5 min)

Open [01_hello.c](examples/01_hello.c) in your editor. Type or inspect the complete program:

```c
#include <stdio.h>
int main(void) {
#ifdef __QNXNTO__
    puts("Hello from native QNX!");
#else
    puts("Hello from POSIX host (not QNX)!");
#endif
    return 0;
}
```

Build it yourself in Windows CMD from the repository root:

```bat
mkdir %LABOUT%
qcc -Vgcc_ntox86_64 -std=c99 -Wall -Wextra -Werror -pedantic -O2 codelab\examples\01_hello.c -o %LABOUT%\hello
scp -o MACs=hmac-sha2-256 %LABOUT%\hello %LOGIN%:evg_codelab_01/hello
ssh -o MACs=hmac-sha2-256 %LOGIN%
```

**QNX shell:**

```sh
cd evg_codelab_01
chmod u+x hello
./hello
echo $?
```

Expected: `Hello from native QNX!` and exit 0. This distinguishes target execution from cross-compilation. If SCP fails because the target lacks an SFTP subsystem, try the host OpenSSH legacy SCP mode (`scp -O ...`) if available. Use a known authorized target only.

**Challenge:** Change the greeting in a disposable copy, compile and run again. A new string on the target demonstrates that you are not executing an old binary.

## 3. Add a periodic task and measure it (10 min)

Open [02_periodic.c](examples/02_periodic.c) and [timing.h](examples/timing.h). The common timing helper is short enough to follow line by line. It uses QNX `TimerTimeout()` with an absolute monotonic release, with a POSIX host-only alternative. An optional `--hrt` requests 100 µs timer tolerance on QNX; it requires an appropriate target configuration and permissions. Timer tolerance is not a guarantee of wake accuracy.

The fundamental scheduling change is to advance the planned release by a fixed period rather than sleeping for 10 ms after the work:

```c
uint64_t release = now_ns() + 10 * PERIOD;
for (unsigned slot = 1; slot <= 100; ++slot, release += PERIOD) {
    wait_until(release, hrt);
    uint64_t c0 = counter();
    /* perform a small calculation */
    uint64_t ticks = counter() - c0;
    uint64_t finish = now_ns();
    /* measure finish - release against PERIOD */
}
```

This snippet explains the structure; the linked complete file includes the actual calculation, error handling and statistics. It records misses rather than stopping, so learners can see the difference from the strict supervisor in the next section.

On QNX, `ClockCycles()` gives a high-resolution elapsed counter. Convert ticks to seconds by dividing by `SYSPAGE_ENTRY(qtime)->cycles_per_sec`. This is elapsed time, not necessarily thread CPU time. The code uses `CLOCK_MONOTONIC` timestamps for deadline checks.

**Windows CMD** (new or previously configured SDP window):

```bat
qcc -Vgcc_ntox86_64 -std=c99 -Wall -Wextra -Werror -pedantic -O2 codelab\examples\02_periodic.c -o %LABOUT%\periodic
scp -o MACs=hmac-sha2-256 %LABOUT%\periodic %LOGIN%:evg_codelab_01/periodic
```

**QNX shell** (inside `evg_codelab_01`):

```sh
chmod u+x periodic
./periodic
echo $?
```

Expected shape (illustrative, not measured QNX output): `samples=100 period_ns=10000000 max_response_ns=... deadline_violations=...`. Exit 0 means no observed misses; exit 2 means at least one measured miss. Try `./periodic --hrt` separately if the ordinary timer is too coarse. If the HRT request is denied, use the standard timer and record that limitation rather than running everything as root.

![Release lateness versus execution](assets/timing.svg)

For scheduled release 0 ms, wake 2 ms and finish 5 ms, lateness is 2 ms, measured wake-to-finish interval is 3 ms, response is 5 ms, and remaining margin is 5 ms. A fast calculation is insufficient when the scheduler wakes the task late. See [QNX TimerTimeout](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html), [ClockCycles](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/clockcycles.html), and [high-resolution timers](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.prog/topic/timing_tolerance.html).

**Challenge:** For wake 8.9 ms and finish 9.1 ms, calculate response and margin. Answer: 9.1 ms and 0.9 ms. If finish is exactly 10 ms, this lab rejects it (strict boundary).

## 4. Add advisory control (10 min)

Open [03_supervisor.c](examples/03_supervisor.c). This final C snapshot extends the periodic pattern with a nonblocking IPv4 UDP socket, input validation, receiver-local freshness and a bounded torque split. Read these regions in order:

1. `parse`: accept canonical `A1 n`; reject out-of-range values and extra bytes.
2. Socket setup and `O_NONBLOCK`: no indefinite wait for the sender.
3. Bounded receive loop: at most eight receive attempts per release.
4. Local `receipt` timestamp: only valid packets renew the lease.
5. Total output and integer front/rear split: advice controls a ratio, never total authority.
6. Wake and pre-commit timing guards: exit without recording the rejected output as committed.

The default bind is loopback, so explicitly bind the target IP for host-to-target exercises. Do not use wildcard binding on public networks. The controller buffers records in memory and writes them after the run to avoid console and CSV I/O in the periodic loop. `counter_ticks` measures a bounded work interval from after wake to before the gate, including any preemption. The CSV's `gate_ns` is not a post-commit timestamp. Its gate response is a different metric from the full completion response in the frozen EVG runtime.

Open [advisor.py](tools/advisor.py). The core sender is:

```python
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.sendto(b'A1 75', (target, 49095))
```

The complete program repeats every 20 ms, using only the Python standard library. The recommendation is deliberately a constant share, not an AI algorithm. An actual optimizer can be substituted only after defining the interface and safety contract.

**Windows CMD:**

```bat
qcc -Vgcc_ntox86_64 -std=c99 -Wall -Wextra -Werror -pedantic -O2 codelab\examples\03_supervisor.c -lsocket -o %LABOUT%\supervisor
scp -o MACs=hmac-sha2-256 %LABOUT%\supervisor %LOGIN%:evg_codelab_01/supervisor
```

**QNX shell:**

```sh
chmod u+x supervisor
./supervisor fallback.csv --cycles 100 --limit 60 --fifo 22
echo $?
```

Expected (if there is no scheduling miss): 100 committed, 100 fallback, exit 0. The output is 30/30 Nm because the limit is 60 Nm. No advisor is required.

The reference supervisor runs used `--fifo 22` with the standard timer, under UID 1000. If your target does not permit that priority, omit `--fifo 22` for a standard-policy learning exercise and report the changed configuration. The optional `--hrt` request was denied in the reference run; do not enable privileges or run as root merely to complete this tutorial. If a timing failure occurs, retain its evidence. The program fails explicitly if a requested scheduling or timer setting cannot be made.

## 5. Break, reject and recover (8 min)

![Authority and failure states](assets/recovery.svg)

Prepare two terminals before running the exercise. In Terminal A (SSH/QNX), run:

```sh
./supervisor recovery.csv --bind 192.168.12.128 --cycles 1500 --limit 60 --fifo 22
# after it exits:
echo $?
```

Use your actual target IP. When `READY` appears, immediately run Terminal B (Windows PowerShell, repository root):

```powershell
py -3.12 -B .\codelab\tools\recovery.py 192.168.12.128
```

The helper starts a real advisor process sending 75%, kills it after 2 seconds, waits 1 second, starts a process sending invalid 150%, kills that after 1 second, then starts a new advisor sending 25% for 3 seconds. It prints actual process IDs and exit codes. The controller runs independently for 15 seconds. Alternatively run `advisor.py TARGET --share 75` in one terminal, stop it with Ctrl+C, wait at least a second, run with `--invalid`, stop it and start `--share 25`.

The expected **ordered** sequence in CSV is 45/15 Nm with 75% advice, 30/30 after expiry, rejected invalid messages with fallback still active, and 15/45 with 25% advice. Initial/final fallback is normal. No exact failover latency from host kill to QNX fallback is claimed; expiry is measured in the receiver clock, not a synchronized host clock. A later scheduling failure must remain a failed run, even if the earlier recovery was observed.

**QNX shell:**

```sh
./supervisor late.csv --cycles 100 --late-slot 20 --fifo 22
echo $?
```

Expected: exit **2**, 20 trace rows, 19 committed cycles; slot 20 `STOP_WAKE`, no committed torque. The fault deliberately sleeps until release + 20 ms, so the guard rejects the slot before receiving or calculating advice. This is a passing expected-stop *test*, not a successful 100-cycle run.

If any run stops unexpectedly, preserve its CSV and report; use a different filename when repeating. VM scheduling disturbances are real observations, not reasons to relax the deadline. For longer experiments, investigate scheduling settings and timer resolution separately.

## 6. Verify independently (10 min)

**Windows CMD**, from the repository root:

```bat
scp -o MACs=hmac-sha2-256 %LOGIN%:evg_codelab_01/fallback.csv %LABOUT%\fallback.csv
scp -o MACs=hmac-sha2-256 %LOGIN%:evg_codelab_01/recovery.csv %LABOUT%\recovery.csv
scp -o MACs=hmac-sha2-256 %LOGIN%:evg_codelab_01/late.csv %LABOUT%\late.csv
py -3.12 -B codelab\tools\audit.py %LABOUT%\fallback.csv --cycles 100 --limit 60
py -3.12 -B codelab\tools\audit.py %LABOUT%\recovery.csv --cycles 1500 --limit 60 --recovery
py -3.12 -B codelab\tools\audit.py %LABOUT%\late.csv --cycles 100 --late-slot 20
```

Also confirm from the fallback audit that `advised=0`, `fallback=100`; compare the recorded QNX exit codes with the expectations. The Python auditor does not import the C algorithm. It checks row count, exact slot sequence, planned period, timestamp order, deadline boundary, packet budget, whether receipt timestamps changed only on valid input, freshness at decision time, output bounds, integer split inequality and expected stop. The recovery mode requires the ordered advice/expiry/invalid/recovery sequence. It cannot independently establish whether the sender process truly died; retain the host process transcript too.

**Challenge:** Before looking at [audit.py](tools/audit.py), write your own small script to calculate maximum gate response: for each committed row, subtract `release_ns` from `gate_ns`, take the maximum and divide by 1,000,000. Then compare with the full auditor result. This checks a measurement, not a universal bound.

Run the negative tests:

```bat
py -3.12 -B codelab\verify_codelab.py
```

The auditor fixtures are hand-calculated; mutations alter temporary copies (missing/duplicate rows, false freshness, incorrect output, timestamps, late deadline, invalid expected-stop record). In the parent EVG repository, the command also validates the real published R08 timing trace against its provenance and recomputes 18,000 completion responses. It is not a native runtime test.

**Challenge:** Copy a successful trace to a disposable file and change one committed `gate_ns` to `release_ns + 10000000`. The audit must exit nonzero. Change the original trace? Never. SHA-256 identifies bytes against a trusted reference; it does not prove authenticity if an attacker can also replace the reference.

## 7. Apply the lesson to EVG–JEV (5 min)

The teaching application is deliberately small. The larger EVG–JEV demonstrator implements an adaptive motor-loss estimator, constrained torque-split optimizer and dual-motor vehicle model. Its protocol, validation and plant integration are more sophisticated than this exercise. Explore these sources and evidence:

| Concept | Existing verified release |
|---|---|
| Absolute timer and tolerance | [evg_runtime_timer.c](../release/EVG_v0.9.5-RC1-R/app/evg_runtime_timer.c) |
| Native scheduling, counters, strict runtime | [evg_qnx_rt_main.c](../release/EVG_v0.9.5-RC1-R/app/evg_qnx_rt_main.c) |
| Reproducible cross-build | [build.py](../release/EVG_v0.9.5-RC1-R/scripts/build.py) |
| Advisor kill and restart | [R03 public trace](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/runs/R03/) |
| Intentional fail-stop | [R07 public trace](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/runs/R07/) |
| Endurance timing | [R08 public trace](../evidence/release_campaign/RVC-01_20261213T002251Z_f781123f/runs/R08/) |
| Independent recorded evidence checks | [verify_submission.py](../scripts/verify/verify_submission.py) |

Run the existing reviewer command `py -3.12 -B scripts\verify_all.py` to check the original recorded evidence. Open `studio/app/jury.html` locally in a browser to explore all seven presentation stages. The original RVC-01 campaign achieved 21/21 expected verdicts, including one intentional stop; R08 completed 18,000 cycles with maximum observed response 8.999857 ms. These are **recorded measurements from the frozen EVG release**, not results of the teaching supervisor. See [release limitations](../docs/RELEASE_STATUS.md).

You have now learned the complete build → execute → measure → break → verify workflow. Compare your results with the [native validation record](VALIDATION.md) and [reference evidence instructions](evidence/README.md), not the original EVG numbers. Record your own configuration and outcomes using the [local validation checklist](LOCAL_VALIDATION.md).
