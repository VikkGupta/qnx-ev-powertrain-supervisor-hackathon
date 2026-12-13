# EVG-JEV Studio

Two offline views use recorded native QNX RVC-01 evidence.

- [Jury mode](app/jury.html): automatic 64-second demonstration. [Instructions and signal fidelity](app/JURY_README.md).
- [Engineering Studio](app/index.html): all 21 cases, detailed signals and timing. [Instructions](app/README.md).
- `replay/`: four original full-resolution replay exports.

Open either HTML file locally in Chrome or Edge. No QNX, external network or additional JavaScript dependencies are needed for replay.

From the repository root:

```powershell
py -3.12 -B .\studio\app\build_data.py --check
Start-Process .\studio\app\jury.html
```

Recorded evidence is not live execution. Do not invent missing telemetry or treat an uncommitted release as a committed plant sample.
