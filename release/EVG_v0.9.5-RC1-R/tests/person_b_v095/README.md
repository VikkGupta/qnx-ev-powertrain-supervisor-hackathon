# Person B v0.9.5 candidate tests

Run from the A2 package root:

```bash
python -m pytest tests/person_b_v095/test_fast_optimizer.py -q
```

The tests compare the faster candidate against the original optimizer and
cover motor-only and battery-aware operation, propulsion, regeneration,
infeasible cases, motor/battery constraints, adaptive coefficients, invalid
inputs and seeded randomized operating points.
