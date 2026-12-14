# Native codelab reference evidence — 14 December 2026

The reference test results were reported by the author from QNX SSH and Windows audit transcripts. The following SHA-256 values were emitted by the auditor for the original CSV bytes. Collect these files from the actual run; do not reconstruct data from the summary. If any file is absent, mark it as absent. Hash matching verifies integrity against these references, not the authenticity of the underlying test environment.

| File | SHA-256 |
|---|---|
| `fallback_standard.csv` | `e73b232fc16cc7fe2959f3589f39d997fbdce390164b562d6c08adcf0a8cffd9` |
| `recovery_standard.csv` | `7309b82f99a86acc86d56e4388b31f99fdcec706a3583f27cfc0fc1eb2fb6c80` |
| `late_standard.csv` | `d7cc838cb841e59fdf1e23e6c032800e67efe498e07f5a41840b044a3edd3441` |

From the repository root in PowerShell, check the archived files and run the independent audits (requires only Python 3.12):

```powershell
Get-FileHash .\codelab\evidence\*_standard.csv -Algorithm SHA256
py -3.12 -B .\codelab\tools\audit.py .\codelab\evidence\fallback_standard.csv --cycles 100 --limit 60
py -3.12 -B .\codelab\tools\audit.py .\codelab\evidence\recovery_standard.csv --cycles 1500 --limit 60 --recovery
py -3.12 -B .\codelab\tools\audit.py .\codelab\evidence\late_standard.csv --cycles 100 --late-slot 20
```

Expected: three audit passes with the counts and gate timing in [VALIDATION.md](../VALIDATION.md). Optional HRT attempts failed with permission denied; the accepted native supervisor runs use FIFO 22 and the standard timer. No original EVG evidence was replaced.
