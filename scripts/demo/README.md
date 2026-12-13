# Optional native recovery demo

This is the recording launcher for the original Windows-hosted VMware QNX 8.0 x86_64 deployment, not a portable QEMU setup. It requires the existing QNX target, networking, mounted second disk at `/data/evg_rc1r_admin`, and a live low-priority keepalive process. Read the frozen release and campaign runbooks first. Python 3.12 and Paramiko are required for native execution.

From repository root:

```powershell
py -3.12 -B .\scripts\demo\Run_QNX_Recovery_Demo.py --repo . --check
py -3.12 -B .\scripts\demo\Run_QNX_Recovery_Demo.py --repo . --timing-proof
py -3.12 -B .\scripts\demo\Run_QNX_Recovery_Demo.py --repo .
```

The first two commands are offline checks. The third performs a fresh 24-second native R03 test with an actual Windows advisor process kill and restart, subject to operator confirmation and credentials. It stores supplemental evidence outside the checkout in a sibling `private/` workspace. It does not reclaim target traces or modify the original campaign. The native run may fail because of virtualized scheduling latency; report its actual verdict. Timing proof is computed from recorded R08 data, not a new kernel trace.
