# EVG–JEV v0.9.4 — Centralized adaptive energy intelligence

Status: host-verified development candidate; release performance and QNX gates remain open. The C plant integrates at 1 ms model substeps, EVG schedules at 10 ms, JEV receives observations every fifth executed batch. The Python process issues a dimensionless front torque preference only; it has no dispatch authority. EVG retains its inherited constrained allocator, robust uncertainty envelope, Guardian and per-substep lease/dispatch checks. The core plant, allocator, Guardian, dispatch, battery and public uncertainty bounds are unchanged from v0.9.3.1.

## Data flow

1. C snapshots current demand/state, road and envelope plus prior pre-integration motor diagnostics (separate model time). The first sample has no prior diagnostic and sets quality=1.
2. Offline `OBS94` pipe and UDP v2 carry the same 21 doubles and metadata. C logs evaluator-only raw plant measurements and outcomes. Only the public DTO enters the Python process. The fault boundary copies the public snapshot and applies seeded experimental sensor errors. No true loss coefficients, uncertainty profile ID, future demand or scenario schedule are passed to JEV.
3. J1 validates chronology, model time, data quality, finite values and domains. It rejects delayed/inconsistent measured data without rejecting a valid current operating context.
4. J2 scalar normalized RLS per axle, residual, information and approximate uncertainty. Separate DC bus consistency monitor detects sustained aggregate motor-power discrepancy against battery terminal power.
5. J3 causal persistence and bounded trend at 50/100/250/500/1000 ms, no prediction control coupling. Causal empirical uncertainty intervals are evaluated by the independent audit, not transmitted or used online.
6. J4 uses the inherited Person B numerical chemical-power optimizer, replacing only the two loss coefficients. Confidence blend with nominal beta. Infeasible nominal or adaptive search never expands EVG authority.
7. J5 v2 lease admission uses a bounded demand-change region, exact session/model hash, source ID, monotonic sequence, 100 ms source/receipt lifetime and per-substep gate. Source-based sequence permits same-session HPC process restart without sequence rollback. If unavailable, EVG uses its existing local fallback (fixed 50:50 preference), not a direct motor command. A lease that expires within an already authorized batch inhibits nonzero advice-dependent dispatch rather than extending it.

## Design decisions

- Protocol v1 retained and opt-in v2 `--jev-v2`; dynamic live requires v2. Offline legacy modes preserved.
- Sensor disturbances applied at the Python observation boundary, not the plant or EVG safety path. This is a simulation test interface, not a sensor driver.
- Public coefficient bounds used for projection; true schedules only in C plant/evaluator. File/process separation is an engineering interface, not a hostile-code security boundary.
- Minimum torque 10 Nm, normalized 100 Nm reference, lambda=0.98 at 20 Hz. Confidence deliberately conservative, especially when either axle lacks excitation. Calibration is experimental and held fixed during the supplied matrix.
- No MPC or bias-state estimation in v0.9.4; neither is required to show adaptive instantaneous optimization. No physical states added. No claim of production functional safety, ASIL compliance or physical vehicle validation.
