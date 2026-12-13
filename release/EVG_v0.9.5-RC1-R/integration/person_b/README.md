# QNX EV Powertrain Supervisor --- JEV Energy Management

**Project:** AI-assisted predictive energy management for a dual-motor
electric vehicle\
**Active Python workstream:** JEV (Python advisory and
energy-optimisation pipeline)\
**Python development branch:** `feature/python-ai-pipeline`\
**Current reference package:** v0.8.3 JEV energy handover\
**Development plan:** EVG v0.9 V-model Implementation Project Report

> **Research and educational prototype only.** This project is not a
> production battery-management system, motor controller, vehicle ECU,
> or safety-certified system. It must not be used to control a real
> vehicle. The Python JEV component is advisory only. Deterministic C
> allocation and Guardian logic retain final authority over permitted
> vehicle behaviour and actuation.

------------------------------------------------------------------------

## 1. Project overview

The project explores how an electric vehicle with front and rear drive
motors can distribute requested wheel torque in a way that reduces
battery energy consumption while preserving the driver's requested
vehicle performance.

The **JEV (intelligent energy-management advisory)** workstream is the
Python component of the wider QNX EV Powertrain Supervisor project. It
will analyse vehicle and battery observations, estimate energy
implications, and recommend a front/rear torque split. The
recommendation is advisory: it does not directly command either motor.

The central objective is:

> Minimise battery energy consumption while delivering equivalent
> driver-requested vehicle performance and respecting motor, battery,
> axle, vehicle, thermal, electrical, and timing constraints.

Energy-saving claims must be supported by controlled comparisons that
preserve equivalent requested wheel torque and operating conditions. A
lower energy number is not meaningful if the vehicle also delivers less
requested performance.

### What we are building

The planned JEV development progresses through several layers:

1.  Read and validate approved vehicle and battery observations.
2.  Build causal features from the current observation and permitted
    history.
3.  Calculate motor/inverter electrical power and losses using an agreed
    model.
4.  Establish deterministic torque-split and energy-optimisation
    baselines.
5.  Develop predictive optimisation using future operating context.
6.  Evaluate an AI-assisted recommendation against deterministic
    baselines.
7.  Integrate the advisory interface with the C allocator and Guardian.
8.  Verify behaviour and compare energy use under matched-performance
    conditions.

The AI component is not assumed to be beneficial simply because it is
AI. It must demonstrate measurable value against simpler deterministic
approaches.

------------------------------------------------------------------------

## 2. System architecture

The intended architecture separates advisory intelligence from
deterministic authority.

``` text
 Vehicle and battery observations
                 |
                 v
       Python JEV advisory
       - input validation
       - causal feature extraction
       - energy/loss evaluation
       - deterministic optimisation
       - predictive optimisation
       - AI-assisted recommendation
                 |
                 v
       Advisory recommendation
                 |
                 v
     C allocator + Guardian
       - validate recommendation
       - enforce physical constraints
       - apply deterministic fallback
       - retain final authority
                 |
                 v
          Vehicle plant
       - front and rear motors
       - battery and vehicle model
                 |
                 v
       Measurements and traces
```

### Important torque-allocation concept

The v0.9 plan proposes one total wheel-torque request, `D`, and a front
torque share, `beta`:

-   Front wheel torque: `W_f = beta × D`
-   Rear wheel torque: `W_r = (1 - beta) × D`

The C allocator is responsible for converting wheel torque to
motor-shaft torque while accounting for gear ratio and drivetrain
efficiency, and for enforcing all final constraints.

This is a proposed architecture to be agreed and integrated. It must not
be confused with the older independent front/rear motor-demand
interface.

### Authority and safety boundary

-   Python JEV may recommend a torque split; it must not write actuator
    commands.
-   Python must not increase physical limits, disable deterministic
    checks, or override Guardian decisions.
-   The C allocator and Guardian independently validate recommendations
    and retain final authority.
-   Missing, stale, invalid, late, or crashed advisory output must not
    compromise deterministic supervision.
-   The deterministic fallback must remain available independently of
    Python/AI availability.

------------------------------------------------------------------------

## 3. Energy model and evaluation principles

The project uses the following basic relationship:

-   Mechanical power: `P_mech = T × omega`
-   DC electrical power: `P_dc = P_mech + P_loss`

The motor/inverter loss model is a key dependency. The existing v0.8.3
reference traces do not, by themselves, establish a calibrated motor
efficiency map or prove that one torque split is more efficient than
another.

The earlier v0.8.3 reference configuration uses identical constant
front/rear motor efficiencies and identical 9:1 gear reductions. Under
equal speed and equal total same-direction torque, that simplified
configuration does not inherently establish a torque-split energy
advantage.

A representative loss model may be used for mathematical development and
testing, but any synthetic parameters or data must be clearly labelled
as synthetic---not as measured or calibrated vehicle behaviour. Person A
and Person B must agree on the loss-model and torque conventions before
the optimiser is treated as meaningful.

### Required comparison strategies

The v0.9 plan calls for comparison of:

1.  **Fixed deterministic split** --- a simple baseline.
2.  **Instantaneous energy optimiser** --- selects a split based on
    current conditions.
3.  **Deterministic predictive optimiser** --- uses causal future
    context or constraints.
4.  **AI-assisted predictive optimiser** --- evaluated against the
    deterministic approaches.

Predictive optimisation must demonstrate a benefit that is not already
achieved by the instantaneous optimiser. All energy comparisons must
preserve equivalent requested performance and report the operating
conditions and constraints.

------------------------------------------------------------------------

## 4. Development methodology: V-model

The project follows a V-model development and verification approach.
Requirements and design decisions on the left side are paired with tests
and validation on the right side.

  -----------------------------------------------------------------------
  Gate                    Focus                   Intended evidence
  ----------------------- ----------------------- -----------------------
  G0                      Baseline, scope and     Agreed requirements,
                          operating conditions    conventions and
                                                  reference setup

  G1                      Motor-loss model and    Reviewed loss model and
                          energy calculations     energy calculation
                                                  tests

  G2                      Deterministic torque    Constraint and fallback
                          allocator               tests

  G3                      Offline Python          Unit tests and
                          algorithms              reproducible offline
                                                  evaluation

  G4                      Interface and           Versioned interface and
                          software-in-the-loop    closed-loop SIL tests
                          (SIL) integration       

  G5                      QNX integrated          Target integration,
                          implementation          timing and
                                                  fault-handling evidence

  G6                      Matched-performance     Reproducible energy
                          energy validation       comparison at
                                                  equivalent performance
  -----------------------------------------------------------------------

These are development gates, not claims that the work has already passed
them. Each gate must be supported by evidence before being marked
complete.

------------------------------------------------------------------------

## 5. Team responsibilities

The work is split between two contributors, with shared decisions at the
interface.

  -----------------------------------------------------------------------
  Workstream                          Main responsibilities
  ----------------------------------- -----------------------------------
  **Person A --- C / QNX / vehicle    Motor and inverter loss model;
  system**                            battery energy feasibility and
                                      limiting; total wheel-torque
                                      allocator; deterministic fallback
                                      and final authority checks;
                                      observation/advisory interface;
                                      asynchronous QNX integration; fault
                                      and timing tests

  **Person B --- Python / JEV**       Trace parser and input validation;
                                      causal features and history
                                      handling; energy/loss calculation
                                      interface; instantaneous optimiser;
                                      predictive optimiser; AI-assisted
                                      approach; offline evaluation and
                                      comparison

  **Joint work**                      Torque and energy conventions;
                                      shared parameters; interface
                                      contract; SIL integration;
                                      matched-performance energy
                                      validation; review of evidence and
                                      release readiness
  -----------------------------------------------------------------------

Cross-boundary changes---especially torque conventions, shared
parameters, and interface schemas---must be agreed before implementation
is treated as integrated.

------------------------------------------------------------------------

## 6. Reference data and trace handling

The current Python work uses the supplied **v0.8.3 JEV energy handover**
as a reference and regression-test package.

It contains two test campaigns:

  Campaign      Software version   Environment
  ------------- ------------------ ---------------------------------------
  `v082_qnx`    v0.8.2             QNX virtual-machine integration tests
  `v083_host`   v0.8.3             Linux host tests

The host campaign is not a QNX target measurement. The QNX campaign is a
VM integration test, not physical hardware-in-the-loop vehicle
validation.

The two campaigns contain 19 scenario runs in total: six scenarios in
the QNX campaign and thirteen in the host campaign, with six scenario
names appearing in both. Scenarios exercise nominal operation and
selected advisory, timing, data, and fault conditions.

### Trace schemas

The parser supports both legacy and v0.8.3 trace schemas:

  Trace type      Legacy v0.8       v0.8.3
  ------------- ------------- ------------
  Release CSV      40 columns   44 columns
  Step CSV         71 columns   73 columns

The v0.8.3 release additions are `gate_stop_ns`, `gate_stop_flags`,
`history_f`, and `history_r`. The step additions are `auth_flags` and
`auth_check_ns`.

Trace interpretation must preserve the difference between: - a
release/decision observation; - a candidate advisory or approval; - an
actual authorised plant dispatch; - a completed or interrupted plant
batch.

A release reaching its decision point does not mean its associated plant
batch completed. Similarly, an accepted candidate does not prove that
the entire batch was dispatched.

### Data-use rules

-   Use `(campaign, prefix, slot)` as release identity; include `sub`
    for a step identity.
-   Preserve integer nanosecond timestamps and original identifiers.
-   Retain non-finite values in fault traces so validation can detect
    them.
-   Do not treat selected regression fixtures as independent ML training
    and test datasets.
-   Do not train on fault-injection scenario identity or treat injected
    cap values as optimal torque targets.
-   Treat `history_f` and `history_r` as end-of-release history, not
    current-decision inputs.
-   Treat `auth_flags`, `auth_check_ns`, `gate_stop_*`, approval fields
    and plant outcome fields as diagnostics/outcomes---not current
    observation features.
-   Historical features require an explicit causal cutoff. Information
    recorded after a decision must not leak into that decision's model
    inputs.

The four currently approved observation inputs for the initial JEV
pipeline are:

  Field         Meaning
  ------------- ------------------------------------
  `request_f`   Front motor-shaft torque request
  `request_r`   Rear motor-shaft torque request
  `soc`         Battery state of charge (fraction)
  `temp`        Battery temperature (°C)

The final runtime observation contract remains subject to joint review.

------------------------------------------------------------------------

## 7. Current implementation progress

This section distinguishes completed host-side Python work from planned or unverified integration. Status below reflects the Person B Python workstream as of **6 December 2026**.

### Completed and tested --- Person B Python work

| Component | Current status |
|---|---|
| v0.8 trace parser and schema support | Implemented and tested for legacy and v0.8.3 schemas |
| Input validation and feature extraction | Implemented and unit-tested |
| Guardian-call eligibility filter | Implemented; distinguishes a Guardian call from plant execution |
| v0.8 feature-processing pipeline | Implemented; existing feature behaviour retained for usable partial releases |
| v0.9 causal history buffer | Implemented; bounded history, stream identity, chronological ordering and late-backfill protection |
| v0.9 history-aware processing pipeline | Implemented; only eligible completed prior releases enter causal history |
| v0.9 motor-loss interface | Implemented and unit-tested; signed mechanical/DC power, non-negative synthetic losses and parameter provenance |
| v0.9 deterministic torque-split optimiser | Implemented as a bounded beta-grid search with motor torque, speed and optional mechanical-power checks |
| Independent optimiser verification | Implemented with analytical and separate equation-based reference cases |
| Provisional v0.9 battery model | Implemented; Thevenin-style voltage/current/power feasibility with explicit limits and rejection reasons |
| Battery-aware torque-split optimisation | Implemented; filters battery-infeasible grid candidates and minimises signed battery chemical power among feasible candidates |
| Signed battery energy accumulator | Implemented; distinguishes discharge, recovered energy, net chemical energy and resistive-loss energy; caller commits only completed plant steps |
| B1.5 optimizer-mode comparison | Implemented; four controlled synthetic scenarios compare motor-only and battery-aware modes |
| Host benchmark | Implemented; reports grid-size execution-time measurements on the development host |

### Current optimiser and battery-model scope

The Python optimiser divides one signed total wheel-torque demand, `D`, using a front share, `beta`:

- Front wheel torque: `W_f = beta * D`
- Rear wheel torque: `W_r = (1 - beta) * D`

It evaluates `N + 1` candidates for `N` grid intervals. Without a configured battery model, it minimises combined motor/inverter DC-terminal power plus auxiliary load. With a configured battery model, it evaluates that aggregate terminal-power demand at the supplied fixed SOC and battery temperature, rejects candidates outside the configured battery power/current feasibility limits, and minimises signed battery chemical power over the remaining grid candidates. Positive chemical power represents discharge; negative chemical power represents recovered energy.

At fixed SOC and temperature, the Thevenin model maps feasible terminal power monotonically to chemical power. Therefore, the battery-aware objective is a more physically meaningful energy boundary, while battery constraints determine which grid candidates remain feasible; the objective transformation alone does not reverse their ranking. The grid search has `O(N)` candidate-evaluation time and `O(1)` candidate-storage memory.

**Important limitations:** this is a finite-grid advisory calculation, not a continuous proof of optimality. `INFEASIBLE` means no tested grid candidate passed the configured constraints. The present operating scope is straight-line motion with non-negative forward motor speeds and the same demand sign on both axles. Reverse operation, steering/yaw, tyre constraints, individual-wheel torque vectoring, Guardian policy and final actuator allocation are outside this Python implementation. A `VALID` result means feasible against the motor and optional battery limits supplied to this component, not fully feasible for the vehicle. The C allocator and Guardian retain final authority.

The battery model is a **provisional synthetic Thevenin equivalent**. Its OCV-versus-SOC relation is piecewise linear and its temperature-dependent resistance relation is provisional; these parameters are not calibrated cell or pack data. SOC and temperature are fixed inputs during each optimisation call: the model does not yet evolve SOC or battery temperature over time, and the stored nominal capacity is not yet used for SOC integration. Python/C parameter alignment and the nonlinear feasibility contract still require joint review with Person A.

The signed energy accumulator keeps terminal and chemical energy boundaries separate. It records elapsed time and energy only when its caller commits a successfully completed plant integration step; rejected, skipped or uncommitted steps must not be counted. Gear-loss diagnostics are not added a second time because drivetrain efficiency is already included in the wheel-to-shaft torque conversion.

The initial motor-loss coefficients, battery parameters and optimiser fixtures are **synthetic**. They are not measured, calibrated or approved vehicle parameters. No verified vehicle energy-saving percentage is claimed.

### Automated test evidence

Latest combined host-side regression run on **8 December 2026**:

| Test group | Passed |
|---|---:|
| v0.8 regression tests | 76 |
| v0.9 causal-history and processing tests | 28 |
| v0.9 motor-loss tests | 30 |
| v0.9 torque-split optimiser tests | 20 |
| v0.9 independent optimiser verification tests | 6 |
| v0.9 battery-model and energy-accounting tests | 37 |
| v0.9 battery-aware optimiser integration tests | 12 |
| v0.9 optimizer-mode comparison tests | 5 |
| **Combined** | **214 / 214** |

These are host-side unit and integration tests. They do not establish QNX target verification, physical vehicle validity, real-time guarantees or functional safety.

### B1.5 motor-only vs battery-aware comparison

A repeatable comparison experiment is available in `scripts/jev_v09/compare_optimizer_modes.py`, with automated checks in `tests/jev_v09/test_optimizer_mode_comparison.py`. Each pair of optimizer runs uses the same wheel-torque demand, front/rear motor speeds, auxiliary load, synthetic motor-loss coefficients, drivetrain settings and beta-grid resolution. The battery-aware run additionally uses the scenario's configured battery power limits at fixed SOC `0.5` and temperature `25 C`. The experiment uses 100 grid intervals (101 candidates).

All coefficients and limits below are **synthetic test parameters**, not calibrated or approved vehicle data. The results are controlled software experiments, not measured vehicle performance or an energy-saving claim.

| Scenario | Motor-only beta / terminal kW | Battery-aware beta / terminal kW | Battery-aware chemical kW | Battery-aware feasible candidates |
|---|---:|---:|---:|---:|
| Unrestricted propulsion | `0.250 / 4.990` | `0.250 / 4.990` | `4.991` | `101 / 101` |
| Unrestricted regeneration | `0.250 / -3.186` | `0.250 / -3.186` | `-3.186` | `101 / 101` |
| Limited discharge | `0.250 / 4.990` | `0.250 / 4.990` | `4.991` | `72 / 101` |
| Limited charging | `0.250 / -3.186` | `0.640 / -3.148` | `-3.147` | `37 / 101` |

The unrestricted scenarios retain the same selected split because all grid candidates remain battery-feasible. In the limited-discharge scenario, 29 candidates are rejected but the motor-only optimum remains feasible. In the limited-charging regeneration scenario, the motor-only optimum is excluded by the configured battery charge-power limit, so the battery-aware optimizer selects a different feasible split. This demonstrates that battery constraints can change the selected torque split; it does not imply that battery-aware mode must always produce a different result.
### Host benchmark evidence

The previously recorded motor-only optimiser benchmark used Python 3.14.6 on Windows 11, one warm-up, three measured repetitions, synthetic coefficients and a fixed operating point (`D = 300 Nm`; both motor speeds `= 100 rad/s`). Median host times were:

| Grid intervals | Candidates | Median host time |
|---:|---:|---:|
| 100 | 101 | 1.476 ms |
| 1,000 | 1,001 | 24.953 ms |
| 10,000 | 10,001 | 217.028 ms |
| 100,000 | 100,001 | 1,466.624 ms |

These are illustrative motor-only host measurements. The battery-aware path has not yet been separately benchmarked. None of these figures are QNX target timings, worst-case execution-time evidence or a hard real-time guarantee.

### Planned / not yet demonstrated

- Separate performance benchmarking of the battery-aware optimiser and larger-grid/runtime trade-offs.
- Joint review and alignment of Python/C motor-loss parameters, battery feasibility, torque conventions and the total-demand/`beta` interface.
- Dynamic SOC and battery thermal-state evolution, if required by the agreed plant and energy model.
- Versioned observation/advisory DTO and software-in-the-loop (SIL) integration.
- Predictive optimisation and an AI-assisted approach, evaluated against deterministic baselines.
- QNX-target integration, timing evidence and fault-handling regression.
- Matched-performance energy validation. No verified energy-saving percentage is claimed at this stage.

## 8. Development roadmap

The v0.9 report proposes the following release sequence. These are
planned milestones; completion requires implementation and evidence.

  -----------------------------------------------------------------------
  Planned release                     Scope
  ----------------------------------- -----------------------------------
  `0.9.0`                             Motor-loss model, energy
                                      calculations and initial baselines

  `0.9.1`                             Deterministic allocator and
                                      instantaneous optimiser

  `0.9.2`                             Versioned observation/advisory
                                      interface and causal features

  `0.9.3`                             Predictive optimiser, AI benchmark
                                      and closed-loop SIL

  `0.9.4`                             Asynchronous QNX integration

  `0.9.5`                             Fault and timing regression

  `1.0`                               Jointly reviewed demonstrator
  -----------------------------------------------------------------------

### Immediate next steps --- Person B
1. Benchmark the battery-aware path separately and assess grid resolution against computational cost.
2. Align the Python battery and motor-loss models with Person A's C implementation, including parameter provenance and feasibility semantics.
3. Agree the total wheel-torque demand, `beta`, wheel/shaft torque and parameter conventions before cross-language integration.
4. Define and test the versioned observation/advisory contract, then connect it through software-in-the-loop (SIL).
5. Develop predictive and AI-assisted approaches only after the deterministic baseline and its constraints are independently verified.
6. Measure timing on the intended QNX target; do not infer target real-time behaviour from Windows host benchmarks.

## 9. Repository structure

The repository contains current work and historical/reference material. The following is a high-level guide; exact contents may evolve.

```text
.
â”œâ”€â”€ common/                 # Shared project definitions and interfaces
â”œâ”€â”€ docs/                   # Project documentation and design references
â”œâ”€â”€ data/                   # Local/reference datasets and fixtures
â”œâ”€â”€ results/                # Generated analysis outputs
â”œâ”€â”€ runtime/                # Runtime references and supplied handover material
â”œâ”€â”€ scripts/
â”‚   â”œâ”€â”€ jev_v08/             # v0.8 trace parsing, validation and feature pipeline
â”‚   â””â”€â”€ jev_v09/             # v0.9 causal history, losses, battery and optimiser
â”œâ”€â”€ src/                    # C/QNX source code
â”œâ”€â”€ tests/
â”‚   â”œâ”€â”€ jev_v08/             # v0.8 regression tests
â”‚   â””â”€â”€ jev_v09/             # v0.9 history, loss, battery and optimiser tests
â”œâ”€â”€ build.cmd               # Existing build helper
â””â”€â”€ README.md               # Main project overview
```

Important v0.9 Python files include:

```text
scripts/jev_v09/
â”œâ”€â”€ causal_history.py
â”œâ”€â”€ process_jev_features.py
â”œâ”€â”€ motor_loss.py
â”œâ”€â”€ battery_model.py
â”œâ”€â”€ torque_split_optimizer.py
â””â”€â”€ benchmark_torque_split_optimizer.py

tests/jev_v09/
â”œâ”€â”€ test_causal_history.py
â”œâ”€â”€ test_process_jev_features.py
â”œâ”€â”€ test_motor_loss.py
â”œâ”€â”€ test_battery_model.py
â”œâ”€â”€ test_torque_split_optimizer.py
â”œâ”€â”€ test_optimizer_verification.py
â””â”€â”€ test_battery_aware_optimizer.py
```

The `data/`, `runtime/` and `results/` folders may contain local reference data, supplied fixtures or generated outputs. Do not stage them indiscriminately. Check `.gitignore` and the team's data-sharing policy before adding any dataset or generated file to Git.

## 10. Running the Python tests

Run commands from the repository root in PowerShell.

### Run all JEV v0.8 and v0.9 tests

```powershell
python -m pytest tests/jev_v08/ tests/jev_v09/ -v
```

### Run the battery model and battery-aware optimiser tests

```powershell
python -m pytest tests/jev_v09/test_battery_model.py tests/jev_v09/test_battery_aware_optimizer.py -v
```

### Run the v0.9 optimiser verification tests

```powershell
python -m pytest tests/jev_v09/test_optimizer_verification.py -v
```

### Run the host-side optimiser benchmark

```powershell
python -m scripts.jev_v09.benchmark_torque_split_optimizer --repeats 5
```

The benchmark reports host execution-time measurements for several beta-grid sizes. It is not a QNX target benchmark or worst-case execution-time test. The Python tests are host-side software tests and do not establish QNX target verification, real-time performance, physical vehicle validity or functional safety.

### Run the B1.5 optimizer-mode comparison

```powershell
python -m scripts.jev_v09.compare_optimizer_modes
python -m pytest tests/jev_v09/test_optimizer_mode_comparison.py -v
```
## 11. Git workflow and collaboration

Person B's Python/JEV changes should remain on:

``` text
feature/python-ai-pipeline
```

Person A's C/QNX work is maintained separately on:

``` text
feature/qnx-integrity-c
```

Use focused commits and stage only intended files.

``` powershell
git branch --show-current
git status --short
git add <specific-files>
git diff --cached --stat
git commit -m "Describe the change"
git push origin feature/python-ai-pipeline
```

Do not use `git add .` without checking the working tree. Avoid
accidentally committing local reference data, generated results, QNX
binaries, SDK files, VM images, credentials, private keys, or local IDE
settings. Coordinate shared interface and parameter changes with Person
A.

------------------------------------------------------------------------

## 12. Scope and limitations

This is an educational engineering simulation and research prototype. It
is not a production BMS, motor controller, vehicle ECU, or
safety-certified system.

In particular: - The supplied traces are selected regression fixtures,
not a representative real-world driving dataset. - The host campaign is
not QNX target evidence. - The QNX VM campaign is not physical HIL or
road-vehicle validation. - Synthetic motor-loss parameters must not be
presented as measured or calibrated values. - Host-side Python tests do
not establish hard-real-time performance, ASIL compliance, or production
safety. - No energy-saving result should be claimed without
matched-performance evaluation and reviewed evidence.

The project's success depends on clear interfaces, causal data handling,
deterministic fallback behaviour, reproducible tests, and fair energy
comparisons---not simply on adding an AI model.
