# JEV v0.8 tests

- `test_v08_trace_parser.py` — parser structure, malformed/duplicate records, schema compatibility and timestamp text preservation.
- `test_v08_trace_quality.py` — release/step matching, tick progression, completed-step counting, skipped-slot accounting and substep ordering.

Run the JEV tests from the repository root with:

```powershell
python -m pytest -v tests/jev_v08
```
