# EV Powertrain Supervisor

**QNX Global Hackathon — initial Person B contribution snapshot**

This repository is being prepared as the clean submission repository
for the EV Powertrain Supervisor project.

It is not yet the final integrated release.

## Project concept

The intended system combines:

- JEV: a Python-based energy-management advisor that estimates motor
  losses and recommends an energy-aware front/rear torque split.
- EVG: an independently authoritative supervisor intended to run
  on QNX and retain final execution authority.

JEV recommendations are advisory. They do not directly command
the vehicle actuators.

## Current repository contents

The initial snapshot contains Person B's optimizer contribution:

- Original bounded-grid torque-split optimizer.
- Faster optimizer candidate.
- Supporting motor-loss and battery models.
- Optimizer parity tests.
- Component-level verification documentation.

See [JEV optimizer documentation](jev/optimizer/README.md).

## Verification status

The copied optimizer component passed 13 tests in the new repository
using Python 3.14.6 and pytest 9.0.3 on Windows.

These tests establish component-level behaviour against the reference
implementation for the cases covered. They do not establish final
integrated JEV performance or QNX runtime verification.

## Pending work

The following remains pending before a final joint release:

- Person A's final EVG/QNX implementation and integration.
- Final shared protocol and advisor integration verification.
- QNX build, deployment and runtime instructions.
- Joint closed-loop and fault testing.
- Final Studio demonstration.
- Final release-campaign evidence.

Empty directories in the repository are reserved for these future
contributions. They must not be interpreted as completed functionality.

## Build and testing

Python 3.10 or later is required.

Install development dependencies:

```powershell
python -m pip install -r requirements-dev.txt
```

Run the current optimizer tests:

```powershell
python -m pytest tests/jev/test_fast_optimizer.py -v
```

## Limitations

The current optimizer contribution uses provisional battery and
synthetic motor-loss models. It is not evidence of physical-vehicle
or hardware-in-the-loop validation.

The complete QNX and JEV system has not yet been accepted as the
final integrated submission release.
