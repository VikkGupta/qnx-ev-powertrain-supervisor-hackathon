# Build, Break and Verify — Deadline-Aware Control on QNX 8.0

**A hands-on EVG–JEV developer codelab.** Intermediate · C + Python · QNX SDP 8.0 x86_64 · approximately 45–60 minutes after the SDK and target are ready.

[Start the step-by-step tutorial](deadline-aware-control.md) | [Local validation checklist](LOCAL_VALIDATION.md) | [Validation status](VALIDATION.md)

You will progressively build a small native application, schedule a 100 Hz task, receive an external advisory value, enforce a bounded simulated torque output, interrupt the advisor, reject a deliberately late cycle and independently audit your own CSV. The toy controller does not control hardware and is not the frozen EVG implementation.

## Video Introduction

[Watch the 90-second codelab introduction](https://youtu.be/W14jhBRMOj4)

```text
 Windows host                       QNX 8.0 target
 advisor.py -- UDP A1 75 -------->  supervisor (C)
                                   100 Hz release; 100 ms receive lease
                                   validate / fallback / bound toy torque
                                              |
                                              v
                                      CSV (after run)
                                              |
 Windows audit.py <------------- copy trace via SCP
```

Start with `examples/01_hello.c`, then `examples/02_periodic.c`, then `examples/03_supervisor.c`. All completed code is provided so you can type or edit it along the way rather than debug transcription errors. No custom website or external Python packages needed.

**Quick offline exercise** (from the parent repository, Python 3.12):

```powershell
py -3.12 -B .\codelab\verify_codelab.py
```

**Native build** (in the initialized QNX SDP command window):

```bat
py -3.12 -B codelab\tools\build.py --qnx --out C:\QNX\Codelab_Build_01
```

This compiles three new teaching targets only. Deployment, real execution and fault exercises are described in [the tutorial](deadline-aware-control.md). Use a new output directory and keep target traces outside Git.

## Status and scope

This codelab is additive and independent of EVG RC1-R. The original source, binary and campaign manifests are untouched. The author reported a successful QNX cross-build (3/3), native periodic/fallback/recovery tests, expected late stop and three independent trace audits on 14 December 2026. See [VALIDATION.md](VALIDATION.md) and [native evidence](evidence/README.md). The optional HRT request was denied; the successful supervisor tests used FIFO priority 22 and the standard timer. No production safety, hard-real-time guarantee, hardware integration, security isolation or authenticated UDP protocol is claimed.

The repository MIT licence applies. See [LICENSE](LICENSE). For the larger application, see the [EVG–JEV release overview](../README.md).
