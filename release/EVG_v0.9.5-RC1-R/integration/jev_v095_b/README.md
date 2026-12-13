# Person B v0.9.5 faster optimizer candidate

This directory contains an additive candidate implementation. The original
`integration/person_b/scripts/jev_v09/torque_split_optimizer.py` remains the
frozen reference and must remain available for A/B comparison and fallback.

## Design

`FastTorqueSplitOptimizer` has the same constructor and `optimize()` interface
as `TorqueSplitOptimizer`. It retains the same bounded beta grid, torque
conversions, motor/battery limits, chemical-power objective, infeasibility
handling, tie-break and result dataclasses.

The candidate reduces repeated work inside the grid search:

1. It prepares battery OCV and temperature-adjusted resistance once per call.
2. It computes scalar motor power and battery feasibility/objective values
   without allocating full evaluation dataclasses for every candidate.
3. It re-evaluates the winning candidate using the original motor and battery
   model methods to construct the normal public result.

It does not change model parameters, physical equations, input contracts,
Guardian rules, C code, QNX settings or UDP messages.

## Import / integration

The candidate can be imported as:

```python
from integration.jev_v095_b.optimizer import FastTorqueSplitOptimizer
```

Person A owns the shared `integration/shared_model.py` wiring. Do not edit the
shared adapter or supervisor independently. Person A can review the candidate
and switch the optimizer class import in an isolated integration change.

## Verification

From the A2 package root:

```bash
python -m pytest tests/person_b_v095/test_fast_optimizer.py -q
```

The tests compare the candidate against the original implementation across
nominal, adaptive, drive, regeneration, battery-boundary, infeasible and
randomized operating points.

The candidate is not yet a jointly accepted release component. Full Windows
A/B timing and integrated `Supervisor.decide()` timing still need to be
measured on the agreed machine before acceptance.
