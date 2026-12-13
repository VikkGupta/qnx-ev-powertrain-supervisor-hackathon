# Person B v0.9.5 recorded-input benchmark

Run from the A2 package root after extracting `QNX_test_data.zip` beside the
`EVG_v0.9.5-A2` source folder so that `target_evidence_A2/` is a sibling:

```bash
python scripts/person_b_v095/benchmark_optimizer_a2.py --repeats 3 --warmups 3
```

The script:

- uses the two supplied A2 JSONL advisor logs;
- evaluates the original and faster optimizer on the same current observation;
- checks status, beta and objective parity before timing;
- tests nominal coefficients and distinct adaptive effective coefficients;
- does not pass recorded `beta` or future observations into either optimizer;
- runs each implementation sequentially and alternates execution order;
- writes raw timings and summary CSV files under `build/person_b_v095/`.

For a quick smoke test only, add `--limit-per-log 20`. Do not use a limited
smoke run as final acceptance evidence.

The script measures optimizer-call latency only. It does not measure the full
`Supervisor.decide()` path, Windows advisor latency, QNX execution or WCET.
