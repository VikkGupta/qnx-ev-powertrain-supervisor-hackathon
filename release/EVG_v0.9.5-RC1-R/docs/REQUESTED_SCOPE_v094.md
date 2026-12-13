# **EVG–JEV v0.9.4 — Centralized Adaptive Energy Intelligence**

**Release objective:** Develop JEV into an intelligent HPC-based powertrain advisor that learns changing physical characteristics, estimates uncertainty and optimizes energy distribution, while EVG retains independent real-time execution authority on QNX.

I reopened the v0.9.3.1 source package, extended journey runner, UDP protocol, existing Python optimizer and pre-JEV fault audit.

Three implementation gaps must be addressed:

- The offline JEV interface currently passes only five operating signals, despite the expanded electrical measurements being available in CSV exports.
- The live UDP observation does not contain the individual motor electrical measurements required for adaptation.
- Live dynamic operation is explicitly disabled, and the current advisory validity policy requires exact equality between current and source torque demand.

These are now part of the v0.9.4 scope.

# **1. Previous versus new system**

### **v0.9.3.1**

Existing physical foundation

Fixed nominal model

Instantaneous optimizer

Fixed efficiency preference

# **35:65**

EVG — QNX

Changing physical vehicle

Controller unaware of exact changes

### **v0.9.4**

Proposed adaptive intelligence

Measured vehicle behaviour

Adaptive model + uncertainty

Dynamic efficiency preference

# **β(t)**

EVG — QNX

Changing physical vehicle

Continuous measurement feedback

The fundamental improvement is that JEV will no longer assume the nominal vehicle model remains accurate throughout the vehicle's operation.

# **2. Complete target architecture**

**Driver**

Demand history

**Navigation**

Road context

**Powertrain**

Electrical telemetry

### **JEV — Central HPC**

Python · 20 Hz

**J1 — Observation processing**

Measurement validity · Chronology · Quality

**J2 — Adaptive learning**

Residual calculationParameter estimationUncertainty estimationChange detection

**J3 — Prediction**

Demand historyPersistence baselineBounded trend predictionForecast uncertainty

**J4 — Energy optimizer**

Estimated motor losses · Operating constraints · Energy objective

**J5 — Advisory manager**

Adaptive preference · Nominal preference · Abstain

UDP observationAdvisory β

### **EVG — Powertrain domain**

QNX · 100 Hz

Communication and freshness validation

Independent allocation + uncertainty envelope

Guardian + dispatch authorization

Local fallback remains available without HPC.

Authorized motor torque

**Physical EV plant — 1 ms integration**

Front motor

Rear motor

Battery

Vehicle dynamics

Hidden physical disturbances

**Measurement fault-injection layer**

Noise · Bias · Frozen signals · Delay · Missing data

Observed feedback to JEV

Prediction is a supporting capability. Adaptive energy optimization is the primary intelligence deliverable.

# **3. System requirements**

| ID     | Requirement                                         | Priority      |
| ------ | --------------------------------------------------- | ------------- |
| R94-01 | Coherent live motor electrical telemetry            | P0            |
| R94-02 | Configurable measurement uncertainty injection      | P0            |
| R94-03 | Online motor-loss parameter estimation              | P0            |
| R94-04 | Estimation confidence and excitation assessment     | P0            |
| R94-05 | Adaptive torque-split optimization                  | P0            |
| R94-06 | Detection of abnormal model discrepancy             | P0            |
| R94-07 | Nominal operation when estimation is unreliable     | P0            |
| R94-08 | Closed-loop adaptive comparison infrastructure      | P0            |
| R94-09 | Live JEV operation during dynamic driving           | P0            |
| R94-10 | Causal demand forecasting                           | P0 — Person B |
| R94-11 | Prediction-informed energy optimization             | P1            |
| R94-12 | Joint sensor-bias and physical parameter estimation | P1            |
| R94-13 | HPC dropout and recovery during adaptation          | P0            |

**No new physical plant states are required for the mandatory scope.**

# **4. J1 — Observation processing**

## **Input, process and output**

| Input                      | Processing                      | Output                      |
| -------------------------- | ------------------------------- | --------------------------- |
| Session and observation ID | Sequence validation             | Chronological observation   |
| Measurement timestamps     | Age and coherence checks        | Valid measurement tuple     |
| Motor torque and speed     | Range and finite-value checks   | Accepted mechanical signals |
| Individual motor DC power  | Plausibility and quality checks | Electrical measurements     |
| SOC, temperature           | Operating-domain checks         | Battery state               |
| Driver demand              | History management              | Current demand and history  |
| Road gradient and friction | Context validation              | Current road conditions     |

## **Required signals**

| Signal                                      | Unit     | Frequency |
| ------------------------------------------- | -------- | --------- |
| Aggregate requested wheel torque            | Nm       | 20 Hz     |
| Vehicle velocity                            | m/s      | 20 Hz     |
| Front/rear measured shaft torque            | Nm       | 20 Hz     |
| Front/rear measured angular velocity        | rad/s    | 20 Hz     |
| Front/rear measured DC power                | W        | 20 Hz     |
| Battery terminal power                      | W        | 20 Hz     |
| Battery current and voltage                 | A, V     | 20 Hz     |
| Battery SOC                                 | Fraction | 20 Hz     |
| Battery temperature                         | °C       | 20 Hz     |
| Road gradient                               | rad      | 20 Hz     |
| Road friction estimate                      | —        | 20 Hz     |
| Charge/discharge envelope                   | W        | 20 Hz     |
| Measurement validity flags                  | Bitmask  | 20 Hz     |
| Measurement model time and acquisition time | ns       | 20 Hz     |

A particularly important distinction is between the previous **invoked torque command** and the **actual measured torque**. The adaptive estimator must use the latter.

The plant diagnostics are evaluated using the pre-integration state. We must preserve that sampling convention and distinguish measurement time from the subsequent committed state time.

# **5. Measurement uncertainty and fault injection**

The pre-JEV audit established that our current measurement model is unrealistically clean.

We should introduce a measurement interface that transforms physical ground truth into simulated sensor observations.

\\[ y\_{\mathrm{meas},k} = y\_{\mathrm{true},k}+b_k+\epsilon_k \\]

Where:

- \\(b_k\\) is systematic measurement bias.
- \\(\epsilon_k\\) is stochastic measurement noise.

**True physical measurements**

Torque · Speed · Electrical power

Random noise

Systematic bias

Frozen signal

Delay / dropout

**JEV-visible observations**

No access to hidden physical truth or injected error values

## **Proposed initial fault matrix**

| ID  | Measurement disturbance        | Proposed intensity       |
| --- | ------------------------------ | ------------------------ |
| M0  | Perfect measurements           | None                     |
| M1  | Electrical power noise         | σ = 25 W                 |
| M2  | Electrical power noise         | σ = 100 W                |
| M3  | Electrical power noise         | σ = 300 W                |
| M4  | Constant power bias            | ±100 W                   |
| M5  | Torque noise                   | σ = 0.1–0.5 Nm           |
| M6  | Angular velocity noise         | σ = 0.5–1 rad/s          |
| M7  | Frozen electrical power        | 1–3 s                    |
| M8  | Measurement delay              | 50–150 ms                |
| M9  | Missing observations           | 1–10 consecutive samples |
| M10 | Invalid/nonfinite observations | Isolated and repeated    |
| M11 | Combined disturbances          | Selected combinations    |

These magnitudes are experimental stress settings, not specifications for actual automotive sensors.

For the initial implementation, inject faults only into JEV's observation path. Do not accidentally corrupt the physical plant state or EVG's independent measurements.

Use seeded noise for reproducibility and separate seeds for final holdout experiments.

# **6. J2 — Adaptive physical model**

This is the principal technical innovation of v0.9.4.

## **6.1 Existing physical model**

For each motor:

\\[ P\_{\mathrm{DC}} = \tau\omega+a\tau^2+b|\omega|+c\omega^2+d \\]

Currently JEV assumes the following nominal coefficients.

| Parameter                     | Front | Rear  |
| ----------------------------- | ----- | ----- |
| Torque-dependent loss \\(a\\) | 0.120 | 0.065 |
| Linear speed loss \\(b\\)     | 0     | 0     |
| Quadratic speed loss \\(c\\)  | 0.004 | 0.006 |
| Energized fixed loss \\(d\\)  | 350 W | 600 W |

The physical plant can now change \\(a\\) without disclosing the actual value to JEV.

## **6.2 Predicted versus measured electrical power**

JEV calculates:

\\[ \hat P\_{\mathrm{DC},k} = \tau_k\omega_k+\hat a_k\tau_k^2+ b|\omega_k|+c\omega_k^2+d \\]

The model residual is:

\\[ \boxed{r_k=P\_{\mathrm{DC,meas},k}-\hat P\_{\mathrm{DC},k}} \\]

A persistent residual may indicate:

- Changing motor efficiency.
- Systematic sensor error.
- An inadequate physical model.
- Incorrect measurement alignment.

It does not automatically prove motor deterioration.

## **6.3 Parameter identification**

Rearrange the motor equation:

\\[ y_k=P\_{\mathrm{DC,meas},k} -\tau_k\omega_k -b|\omega_k|-c\omega_k^2-d \\]

Define:

\\[ \phi_k=\tau_k^2 \\]

The identification problem becomes:

\\[ \boxed{y_k=\phi_k a_k+\epsilon_k} \\]

Instead of directly dividing every measurement by torque squared, estimate the coefficient from a history of observations.

### **Parameter estimation principle**

Nominal model

Adapted model

Measurements

Illustration of the regression problem, not an actual estimator result.

The estimator learns the slope of the relationship rather than treating each noisy observation as an independent estimate.

## **6.4 Recursive least squares**

The primary algorithm will be scalar recursive least squares (RLS), independently for each motor.

\\[ K_k= \frac{P\_{k-1}\phi_k} {\lambda+\phi_k^2P\_{k-1}} \\]

\\[ \hat a_k= \hat a\_{k-1} +K_k(y_k-\phi_k\hat a\_{k-1}) \\]

\\[ P_k= \frac{P\_{k-1}-K_k\phi_kP\_{k-1}} {\lambda} \\]

Here, \\(P_k\\) is the estimator covariance-like state, not electrical power.

For numerical conditioning, normalize the regression using a reference shaft torque of 100 Nm.

\\[ x_k=\left(\frac{\tau_k}{100}\right)^2 \\]

\\[ y_k=x_k\theta_k+\epsilon_k, \qquad \theta_k=100^2a_k \\]

### **Initial estimator calibration**

| Parameter                | Proposed initial value         |
| ------------------------ | ------------------------------ |
| Initial front estimate   | 0.120                          |
| Initial rear estimate    | 0.065                          |
| Update frequency         | 20 Hz                          |
| Minimum torque magnitude | 10 Nm initially                |
| Forgetting factor        | 0.98 initially                 |
| Sensitivity sweep        | 0.95, 0.98, 0.995              |
| Residual noise estimate  | Configurable                   |
| Outlier treatment        | Robust weighting               |
| Confidence               | Information and residual based |

At 20 Hz, a forgetting factor of 0.98 corresponds to approximately 2.48 seconds of exponential memory time constant.

### **Estimator responsiveness**

Forgetting factor λ**0.980**

Memory time constant

# **2.47 s**

Weight of a 5-second-old sample

# **13.3%**

Assumes regular accepted observations at 20 Hz. Missing samples require elapsed-time-aware forgetting.

Higher forgetting improves response to changing parameters but increases sensitivity to noise. The initial calibration is only a starting point for comparative experiments.

# **7. Uncertainty, confidence and change detection**

RLS alone is insufficient. It can converge to an incorrect parameter if the underlying measurements are biased.

We need to assess four separate uncertainties.

| Uncertainty | Meaning                                         | JEV response                   |
| ----------- | ----------------------------------------------- | ------------------------------ |
| Physical    | Actual coefficients change                      | Adapt estimated parameters     |
| Measurement | Sensor noise, bias and timing errors            | Weight or reject observations  |
| Estimation  | Insufficient information to identify parameters | Reduce confidence              |
| Prediction  | Unknown future driver demand                    | Reduce reliance on forecasting |

## **7.1 Excitation assessment**

For the normalized regression, maintain a discounted measure of information:

\\[ \mathcal I_k=\lambda\mathcal I\_{k-1}+w_kx_k^2 \\]

At low motor torque, \\(x_k\\) becomes small and the observations contain little information about the torque-dependent coefficient.

JEV should not claim high confidence merely because many samples have been received.

## **7.2 Estimator uncertainty**

Maintain an approximate uncertainty indicator based on the residual variance and accumulated information.

\\[ \sigma\_{\hat\theta}\approx \sqrt{\frac{\hat\sigma_r^2}{\mathcal I}} \\]

\\[ \sigma\_{\hat a}= \frac{\sigma\_{\hat\theta}}{100^2} \\]

This is an approximate statistical uncertainty indicator, not a calibrated probability guarantee, particularly under changing parameters or biased measurements.

## **7.3 Operating states**

| State           | Behaviour                                         |
| --------------- | ------------------------------------------------- |
| Initializing    | Nominal preference while gathering data           |
| Tracking        | Adaptive optimization enabled                     |
| Low confidence  | Hold estimates, reduce adaptive influence         |
| Discrepancy     | Report persistent mismatch; reassess measurements |
| Nominal/abstain | Nominal JEV preference or EVG local fallback      |

A persistent residual must not cause permanent rejection of every new observation. Otherwise, a genuine physical parameter change could prevent the estimator from ever adapting.

We therefore need separate handling for isolated outliers and sustained changes.

### **Optional: sensor bias estimation**

\\[ y_k=a_k\tau_k^2+b\_{\mathrm{sensor}}+\epsilon_k \\]

This two-parameter model can estimate both torque-dependent losses and constant measurement offset.

However, at nearly constant torque, the two parameters are not independently identifiable. Also, a physical change in constant motor loss is indistinguishable from a constant DC power bias using this measurement alone.

For this reason, bias estimation should follow the scalar estimator rather than be a prerequisite.

# **8. J3 — Future demand prediction**

**Person B's primary algorithmic work package.**

## **Inputs**

- Timestamped demand history.
- Vehicle speed history.
- Current motor speeds.
- Current road gradient.
- Current operating conditions.

## **Prediction horizons**

\\[ H=[50,100,250,500,1000]\text{ ms} \\]

## **Predictor A — Persistence**

\\[ \hat D(t+h)=D(t) \\]

## **Predictor B — Bounded trend**

\\[ \hat D(t+h)=D(t)+\hat{\dot D}(t)h \\]

The trend is estimated only from past observations and constrained to reasonable demand-change bounds.

### **Demand forecasting concept**

Estimated demand rate**600 Nm/s**

+50 ms**1030 Nm**

+100 ms**1060 Nm**

+250 ms**1150 Nm**

+500 ms**1300 Nm**

+1000 ms**1600 Nm**

Illustrative prediction at a current demand of 1,000 Nm; not recorded prediction performance.

The predictor will be evaluated against persistence using MAE, RMSE, signed bias and coverage at every forecast horizon.

**Important:** improved prediction accuracy is not automatically equivalent to improved energy management.

For prediction to provide additional control benefit, we need an intertemporal constraint or objective, such as motor torque slew, anticipated power availability or future energy deployment.

Before implementing a predictive optimizer, run a perfect-preview experiment to determine whether there is a meaningful opportunity. If not, retain demand prediction as an independently demonstrated HPC capability.

Do not force MPC into the release merely to call it predictive control.

# **9. J4 — Adaptive energy optimization**

## **Optimization objective**

JEV attempts to minimize chemical battery power for the requested mechanical performance.

\\[ \min\_{\beta\in[0,1]}P\_{\mathrm{chem}}(\beta) \\]

Where \\(\beta\\) is the preferred front share of aggregate wheel torque.

\\[ W_f=\beta D \\]

\\[ W_r=(1-\beta)D \\]

Using the estimated loss parameters:

\\[ \hat P\_{\mathrm{loss},f} =\hat a_f\tau_f^2+b_f|\omega_f|+ c_f\omega_f^2+d_f \\]

\\[ \hat P\_{\mathrm{loss},r} =\hat a_r\tau_r^2+b_r|\omega_r|+ c_r\omega_r^2+d_r \\]

The battery model then evaluates the estimated total DC power, current, resistance losses and chemical power.

## **9.1 Independent analytical optimum**

When both motors share the same transmission characteristics, and torque, battery and traction constraints are inactive:

\\[ \boxed{\beta^\*= \frac{\hat a_r}{\hat a_f+\hat a_r}} \\]

This provides a simple analytical reference for verifying the numerical optimizer.

### **Adaptive torque optimization**

Estimated front loss coefficient**0.120**

Estimated rear loss coefficient**0.180**

**Nominal preference**

35.1%

64.9%

Torque-dependent motor loss: 905.5 W

**Adaptive preference**

60.0%

40.0%

Torque-dependent motor loss: 720.0 W

Estimated torque-dependent loss reduction

# **20.48%**

Illustration at 100 Nm aggregate shaft torque, assuming accurate estimates and nonbinding constraints. This is not a reduction in total vehicle energy consumption.

## **9.2 Confidence-aware optimization**

Rather than switch abruptly from nominal to adaptive operation, use a confidence-weighted preference:

\\[ \beta\_{\mathrm{JEV}}= (1-q)\beta\_{\mathrm{nominal}}+ q\beta\_{\mathrm{adaptive}} \\]

Where \\(q\\) is a bounded engineering confidence score between zero and one.

### **Advisory confidence blending**

Adaptive confidence**75%**

53.8%

46.2%

Front preferenceRear preference

Nominal optimum 35.1:64.9; estimated adaptive optimum 60:40. EVG independently determines the executable allocation.

This score is not a safety guarantee. EVG does not rely on it for physical authorization.

The existing Python numerical optimizer should be extended to accept estimated motor coefficients rather than rewriting the entire optimization package. Preserve the inherited Person B implementation as the nominal reference.

# **10. J5 — Advisory management and live integration**

This is the most important integration work package.

## **10.1 Current versus proposed protocol**

| Property                       | Existing UDP v1     | Proposed UDP v2                         |
| ------------------------------ | ------------------- | --------------------------------------- |
| Observation size               | 148 bytes           | Extended fixed-size schema              |
| Advisory size                  | 80 bytes            | Retain compact structure where possible |
| Current demand and state       | Supported           | Supported                               |
| Individual motor power         | Missing             | Added                                   |
| Coherent measured torque/speed | Missing             | Added                                   |
| Measurement chronology         | Limited             | Explicit                                |
| Dynamic demand acceptance      | Exact equality      | Bounded change policy                   |
| Freshness limit                | 100 ms              | Retained                                |
| Replay protection              | Implemented         | Retained                                |
| Receiver budget                | Eight packets/batch | Retained                                |

Use explicit network byte order and protocol version validation. Do not transmit native C structures.

Preserve v1 compatibility tests. v2 must have separate golden-packet vectors and reject incompatible packet versions.

The adaptive coefficients, confidence, residuals and prediction history can remain in JEV's diagnostic log. They do not all need to be sent back to EVG.

**The authoritative advisory remains a dimensionless torque-split preference, not direct motor torque commands.**

## **10.2 Resolve changing-demand rejection**

Currently, `evg_lease_fresh()` includes:

```
demand == l->demand
```

This works for the previous piecewise-constant torque schedule but is unsuitable for continuously varying demand.

We should explicitly introduce a bounded validity region for v2 advisory use.

A proposed policy is:

\\[ |D\_{\mathrm{current}}-D\_{\mathrm{source}}| \leq D\_{\mathrm{abs}}+ k_D|D\_{\mathrm{source}}| \\]

Initial experimental values:

\\[ D\_{\mathrm{abs}}=50\text{ Nm}, \qquad k_D=0.05 \\]

Require the same nonzero demand direction, with a small deadband around zero. Reject the preference at propulsion-to-regeneration transitions and when demand changes exceed the permitted region.

These are proposed tuning parameters, not verified thresholds.

### **Live advisory authorization**

Correct session, version and configuration

Pass

Known observation and increasing sequence

Pass

Source and receipt age within 100 ms

Pass

Finite preference within [0,1]

Pass

Demand inside permitted validity region

Pass

Current physical feasibility

**Use preference**

Local constrained allocation

**Any failure**

Existing local fallback or inhibition

The allocator must always recompute feasible torques using current operating conditions.

Retain the existing per-substep dispatch and lease-expiry checks. No communication failure may extend an expired lease.

# **11. Timing architecture**

### **Multi-rate execution**

**Physical plant**1000 Hz

1 ms model or execution interval

**EVG — QNX**100 Hz

10 ms model or execution interval

**JEV — HPC**20 Hz

50 ms model or execution interval

0 ms50 ms100 ms

| Operation                             | Proposed timing target        |
| ------------------------------------- | ----------------------------- |
| EVG execution                         | Existing 10 ms control period |
| JEV observation reception             | Every 50 ms nominally         |
| Measurement processing and estimation | Below 2 ms on host            |
| Optimization and advisory generation  | Below 10 ms typical target    |
| Source-to-advisory-use latency        | Preferably below 50 ms        |
| Maximum advisory validity             | 100 ms                        |
| QNX communication                     | Nonblocking                   |

These are development targets, not achieved timing results.

The 1 ms plant integration remains computational substepping within the 100 Hz QNX runtime.

# **12. Comparative evaluation**

The most important result of v0.9.4 will be the addition of adaptive JEV to our existing comparison graphs.

## **Controller modes**

| Mode | Controller                                        |
| ---- | ------------------------------------------------- |
| C0   | Fixed 50:50 allocation                            |
| C1   | Nominal EVG analytical                            |
| C2   | Existing nominal JEV numerical                    |
| C3   | Adaptive JEV                                      |
| C4   | Adaptive JEV with demand prediction — conditional |
| REF  | Perfect-knowledge instantaneous reference         |

The perfect-knowledge reference knows the actual physical coefficients. Adaptive JEV does not.

For fair comparisons, use identical road conditions, initial states, driver references, disturbance schedules and public uncertainty bounds. Compare matched delivered mechanical performance, not simply matched input files.

## **Primary benchmark scenarios**

**S01-U3**24 seconds

High-load rear motor-loss step. Best short adaptation demonstration.

Available reference improvement**1.472 Wh**

Proposed 80% recovery target

1.178 Wh

**S12-U3**180 seconds

Repeated acceleration and low-excitation intervals.

Available reference improvement**0.960 Wh**

Proposed 80% recovery target

0.768 Wh

**S13-U5**600 seconds

Multiple parameter changes, road variation and recovery.

Available reference improvement**1.765 Wh**

Proposed 80% recovery target

1.412 Wh

These are existing perfect-knowledge benchmark results and proposed adaptive targets. The reference should also be rerun at the same advisory cadence as adaptive JEV to separate estimator performance from execution-rate differences.

## **12.1 Optimization recovery KPI**

\\[ \boxed{ R\_{\mathrm{recovery}}= \frac{E\_{\mathrm{nominal}}-E\_{\mathrm{adaptive}}} {E\_{\mathrm{nominal}}-E\_{\mathrm{reference}}} } \\]

### **S01-U3 — adaptive performance target**

Hypothetical adaptive energy**589.200 Wh**

Energy saved vs nominal**1.023 Wh**

Net energy improvement**0.173%**

Recovered reference opportunity

# **69.5%**

Interactive acceptance-target calculator, not an achieved adaptive result.

This KPI is more meaningful than merely reporting small overall energy improvements.

For U0 nominal operation, where the available improvement is approximately zero, use absolute energy differences instead of this ratio.

## **12.2 Performance KPIs**

| Category               | Metrics                                          |
| ---------------------- | ------------------------------------------------ |
| Energy                 | Net Wh, Wh/km, motor-loss reduction              |
| Regeneration           | Recovered Wh, charging power                     |
| Mechanical performance | Torque tracking, wheel work, distance, speed     |
| Adaptation             | Parameter RMSE, convergence time, tracking error |
| Robustness             | Invalid samples, false adaptation, residuals     |
| Confidence             | Useful observation coverage, abstention duration |
| Prediction             | MAE and RMSE per horizon                         |
| Runtime                | JEV computation time, QNX timing                 |
| Communication          | Advice coverage, age, rejection, fallback        |

# **13. Software structure**

Proposed additions to the existing release:

```
EVG_v0.9.4/
│
├── config/
│   ├── model.json
│   ├── uncertainty_bounds.json
│   ├── extended_journeys.json
│   ├── estimator_config.json          NEW
│   └── measurement_faults.json        NEW
│
├── common/
│   ├── evg_link.h                     EXTEND
│   └── evg_measurement.h              NEW
│
├── src/
│   ├── evg_link.c                     EXTEND
│   └── evg_measurement.c              NEW
│
├── app/
│   ├── evg_qnx_rt_main.c              EXTEND
│   ├── evg_dynamic_compare.c          EXTEND
│   └── evg_journey_compare.c          EXTEND
│
├── integration/
│   ├── protocol.py                    EXTEND
│   ├── jev_udp_adapter.py             EXTEND
│   ├── shared_model.py                EXTEND
│   ├── person_b/                      PRESERVE
│   │
│   └── adaptive_jev/
│       ├── observation.py
│       ├── measurement_faults.py
│       ├── residuals.py
│       ├── estimator.py
│       ├── confidence.py
│       ├── predictor.py
│       ├── optimizer.py
│       └── supervisor.py
│
├── scripts/
│   ├── run_jev_offline.py             EXTEND
│   ├── run_v094.py
│   ├── check_v094.py
│   └── plot_adaptive_results.py
│
├── tests/
│   ├── test_measurement.c
│   ├── test_link_v2.c
│   ├── test_estimator.py
│   ├── test_confidence.py
│   ├── test_prediction.py
│   └── test_adaptive_optimizer.py
│
└── docs/
    ├── ARCHITECTURE_v094.md
    ├── JEV_ALGORITHM_SPEC.md
    ├── INTERFACE_v2.md
    ├── VERIFICATION_v094.md
    └── QNX_RUNBOOK_v094.md
```

The existing physical plant, battery equations, Guardian, deterministic allocator and uncertainty bounds should remain unchanged unless a demonstrated defect requires correction.

# **14. Incremental build sequence**

94.1

**Measurement and interface foundation**

Unify coherent observation DTO across CSV, offline pipe and future UDP. Add deterministic sensor disturbances.

Estimated effort: 1–2 h

94.2

**Adaptive estimator**

Implement normalized scalar RLS, residuals, confidence and excitation assessment. Evaluate recorded telemetry.

Estimated effort: 2–3 h

94.3

**Adaptive optimizer**

Connect estimated coefficients to the existing optimizer. Add advisory confidence blending and nominal mode.

Estimated effort: 1–2 h

94.4

**Offline closed-loop integration**

Run adaptive JEV inside the causal closed-loop experiments. Compare energy and mechanical performance.

Estimated effort: 2–3 h

94.5

**UDP v2 and dynamic QNX integration**

Extend wire protocol, enable dynamic live operation, implement bounded advisory validity.

Estimated effort: 3–5 h

94.6

**Focused fault campaign**

Evaluate noise, bias, dropout, malformed advice and estimator fallback.

Estimated effort: 2–3 h

94.7

**Target smoke and release packaging**

Execute representative adaptive scenario on QNX and publish evidence.

Estimated effort: 1–2 h

Estimated mandatory development effort: **12–20 engineering hours**, excluding unexpected integration issues and Person B's parallel work. This is a planning estimate, not a guarantee.

The key sequencing decision is to demonstrate adaptive value offline before investing time in live protocol integration.

# **15. Person A and Person B responsibilities**

| Work package                  | Person A             | Person B                   |
| ----------------------------- | -------------------- | -------------------------- |
| Observation contract          | Lead                 | Review                     |
| Measurement fault layer       | Lead                 | Support                    |
| Adaptive parameter estimation | Lead                 | —                          |
| Confidence assessment         | Lead                 | —                          |
| Adaptive optimizer            | Lead                 | Review inherited optimizer |
| Demand prediction             | Interface definition | Lead                       |
| Forecast evaluation           | Review               | Lead                       |
| Predictive optimization       | Lead if justified    | Support                    |
| UDP v2                        | Lead                 | —                          |
| QNX integration               | Lead                 | —                          |
| Dashboard telemetry schema    | Define               | Implement reader           |
| Comparative plots             | Supply evidence      | Lead visualization         |

Person B should not need to modify the C plant, Guardian or QNX application.

He can independently complete prediction, forecast evaluation and the initial dashboard data-processing components.

# **16. Acceptance criteria**

### **Release verification checklist**

0/12

G94-01

Original v0.9.3.1 nominal regression preserved

G94-02

No hidden truth or future measurements exposed to JEV

G94-03

Estimator tracks both motors under noise-free step and ramp tests

G94-04

Estimator remains bounded under measurement noise and missing data

G94-05

Low excitation reduces confidence appropriately

G94-06

Adaptive JEV improves on nominal EVG at matched performance

G94-07

Adaptive JEV does not materially degrade nominal U0 energy

G94-08

UDP v2 rejects malformed, stale and replayed packets

G94-09

Dynamic live JEV executes on QNX

G94-10

HPC loss triggers independent EVG fallback

G94-11

Forecasting evaluated against persistence

G94-12

All demonstrated results traceable to recorded telemetry

### **Proposed quantitative targets**

| KPI                                                         | Initial target           |
| ----------------------------------------------------------- | ------------------------ |
| Recovery of reference energy opportunity, noise-free U3     | ≥80%                     |
| Recovery under 100 W random power noise                     | ≥50%                     |
| Energy penalty in nominal U0                                | ≤0.05%                   |
| Parameter error after convergence under adequate excitation | ≤0.01 W/Nm²              |
| Nominal live dynamic advice coverage                        | ≥90% of eligible batches |
| Executed torque authority violations                        | 0 observed               |
| Expired nonzero advised dispatches                          | 0 observed               |
| QNX deadline misses in selected demonstration               | 0 observed               |

These thresholds are proposed engineering acceptance targets. We must freeze them before the final evaluation, retain separate tuning and holdout experiments, and report failures rather than adjust the criteria afterwards.

# **17. How v0.9.4 completes the hackathon vision**

**Centralized**

Python intelligence executes on a separate HPC-representative host.

**Adaptive**

JEV identifies changing vehicle characteristics from measured behaviour.

**Energy intelligence**

Estimated physical characteristics influence energy-optimal torque distribution.

**Distributed**

HPC and QNX communicate using an explicit observation/advisory protocol.

**Independent authority**

EVG independently determines permissible motor commands.

**Real-time execution**

QNX runs the scheduled powertrain supervisory application.

## **Final roadmap**

**v0.9.3.1 — Physical vehicle and environment**

QNX smoke verified

**v0.9.4 — Adaptive energy intelligence**

Build next

**v0.9.5 — Integrated tuning and comparative evaluation**

Optimize demonstrated performance

**v0.9.6 — Engineering Studio**

Product design and interaction

**v1.0 — Hackathon demonstration**

Video, documentation and submission

**My recommended scope decision:** make online adaptive energy optimization mandatory, and make prediction-informed optimization conditional on demonstrated numerical benefit.

The biggest unresolved technical risk is distinguishing real physical changes from measurement errors during low-torque operation. The second is retaining useful live advisory coverage during dynamic driving without weakening EVG's independent authorization.

If we solve these two problems, v0.9.4 will contain the central technical innovation of our final product—not merely a second optimizer running alongside QNX.