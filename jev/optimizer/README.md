# JEV Torque-Split Optimizer

## Status

This directory contains Person B's v0.9.5 faster optimizer candidate,
its original reference implementation, and the supporting mathematical
models.

The faster candidate has passed its 13 component-level parity tests in
the submission repository. It has not yet been accepted as the final
integrated JEV release component.

## Files

| File | Purpose |
|---|---|
| `fast_optimizer.py` | Faster bounded-grid optimizer candidate |
| `torque_split_optimizer.py` | Original reference optimizer |
| `battery_model.py` | Battery feasibility and chemical-power model |
| `motor_loss.py` | Parameterized motor/inverter loss model |
| `__init__.py` | Python package marker |

## Implementation

The optimizer searches for a preferred front/rear torque split using
a bounded beta grid.

The faster candidate retains the reference implementation's:

- Grid and candidate selection logic.
- Physical equations and operating limits.
- Feasibility classification.
- Objective and tie-breaking behaviour.
- Public result types and optimization interface.

It reduces repeated work inside the candidate search by:

1. Calculating battery open-circuit voltage and resistance once per call.
2. Evaluating scalar motor power without allocating evaluation objects
   for every candidate.
3. Evaluating battery feasibility and objective using scalar calculations.
4. Re-evaluating the winning candidate using the original model methods.

The reference implementation remains available for comparison and
fallback.

## Verification

Run from the repository root:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests/jev/test_fast_optimizer.py -v
```

The component test suite checks:

- Motoring, regeneration and zero demand.
- Battery-aware operation and active limits.
- Infeasible operating points.
- Motor-limit boundaries.
- Nominal and adaptive motor coefficients.
- Randomized parity against the reference.
- Invalid input handling.
- Battery input validation.
- Preservation of the candidate grid.

Initial submission-repository verification:

- 13 tests passed.
- Python 3.14.6.
- pytest 9.0.3.
- Windows.

This is component-level verification, not full JEV supervisor,
QNX runtime, or worst-case execution-time verification.

## Model limitations

The supporting motor-loss model uses a synthetic, replaceable
quadratic loss model. Its coefficients are not measured vehicle data.

The battery model is a provisional Thevenin model. It evaluates
instantaneous feasibility and battery power; it does not simulate
the evolution of SOC or battery temperature over time.

These models must not be presented as production-calibrated models.

## Integration status

The faster candidate is not yet wired into the final shared supervisor.
Person A owns the shared adapter and final integration.

The original reference optimizer must remain available until the
joint integration and acceptance process is complete.
