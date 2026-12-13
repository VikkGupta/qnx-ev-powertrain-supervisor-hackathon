# Algorithm specification

## J1: public observation

`integration/adaptive_jev/observation.py` defines fields. Current context and prior coherent mechanical/electrical tuple are distinct; a valid diagnostic tuple is within 5 ms model age, monotonic and finite. Battery terminal power must agree with I×V within 1 W. Faulted measurements do not directly alter current state or the EVG plant. Independent current context validation prevents malformed demand/state from reaching the optimizer.

## J2: normalized scalar RLS

Each axle regresses `y = Pdc - torque*omega - b*abs(omega) - c*omega^2 - d` on `x=(torque/100)^2`, with theta=10000*a. Information-form scalar RLS uses exponentially decayed information and initial prior 0.01; decay is lambda^(elapsed model time / 50 ms). Weighted correction is `theta += w*x*(y-x*theta)/(I+prior+w*x^2)`. Project a to public bounds. Unobserved and low-torque samples decay information and disable adaptive influence, without changing estimate. Isolated large innovations are rejected; three consistent-sign large innovations permit robustly weighted correction. Residual variance is exponentially smoothed, with a noise floor. Confidence uses excitation and approximate `sqrt(var/I)/10000`; discrepancy halves confidence. Supervisor uses minimum confidence of both axles and rejects adaptation on sustained aggregate DC-bus residual. Exact calibration in `config/estimator_config.json`.

The confidence is an engineering heuristic, not a calibrated probability. Bias and physical changes can be confounded. The independent bus check helps detect power-sensor bias/freeze only when battery power is independently measured; common-mode faults can defeat it. Torque/speed errors are errors-in-variables. Conservative low-excitation policy causes long-journey target failures; do not lower confidence thresholds just to improve the reported benchmark.

## J3: causal forecast

Persistence uses current demand. Trend uses the oldest/current pair of a five-observation history, clipped to ±3000 Nm/s. Output horizons: 50, 100, 250, 500, 1000 ms. Forecast errors and rolling empirical 90% interval coverage evaluated after target measurements mature; no forecast affects split, no perfect-preview claim. Forecasts are not validated on real driving.

## J4/J5

`integration/shared_model.py` constructs Person B's original optimizer, with optional replacement loss coefficients. Both nominal and adaptive candidates are bounded-grid battery-chemical-power searches (200 intervals by default); blend `(1-q)*beta_nom + q*beta_adapt`. EVG may choose different executable torques, reduce them or inhibit independently. For equal ratios and unconstrained matched-speed operation, analytic optimum `a_rear/(a_front+a_rear)` is an independent test reference. When adaptation is untrusted, use nominal JEV preference if feasible; when JEV unavailable, EVG local fallback.

## Fault calibration

M0 perfect, M1/M2/M3 independent 25/100/300 W Gaussian motor power noise, M4 +100 W rear power bias, M5 0.3 Nm torque noise, M6 0.75 rad/s speed noise, M7 40-sample power freeze, M8 2-sample delay, M9 10-sample missing block, M10 5-sample nonfinite block, M11 combined noise/delay. M7/M9/M10 windows repeat every 200 observations. These are representative synthetic stress settings, not actual sensor specs; JSON is editable in a working copy. Delivered fault campaign seed 731; smoke seed 94. No exhaustive magnitude/seed sweep.
