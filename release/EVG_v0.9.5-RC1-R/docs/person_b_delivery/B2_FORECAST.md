# Person B v0.9.5-A2 — Task B2 forecast evaluation

**Date:** 11 December 2026  
**Scope:** Evaluate the existing persistence and bounded-trend predictors. No predictor replacement and no forecast-based torque control.

## 1. Executive summary

The existing bounded-trend predictor had lower mean absolute error (MAE) than persistence at all five forecast horizons on both supplied recorded QNX advisor logs.

The pooled MAE across the two supplied logs was:

| Forecast horizon | Persistence MAE (Nm) | Bounded-trend MAE (Nm) |
|---:|---:|---:|
| 50 ms | 1.632472 | 0.045862 |
| 100 ms | 3.260592 | 0.108999 |
| 250 ms | 8.126178 | 0.402696 |
| 500 ms | 16.172223 | 1.243558 |
| 1,000 ms | 32.018046 | 4.271830 |

For these two synthetic profiles, trend prediction was more accurate at every tested horizon. Error increased with horizon for both methods, but the trend method remained substantially better in these recordings.

This is forecast-accuracy evidence only. It does not show lower energy consumption, does not justify connecting forecasts to torque control, and does not establish generalization to real driving or unseen profiles.

## 2. Predictor being evaluated

The A2 implementation is `integration/adaptive_jev/predictor.py`.

- **Persistence:** predicts the current signed wheel-torque demand `d` at every future horizon.
- **Bounded trend:** keeps up to five recent `(model_time, demand)` observations; estimates a demand rate from the oldest retained observation to the current observation; clips that rate to the configured `demand_rate_limit_nm_s`; then extrapolates from current demand.
- Horizons: 50, 100, 250, 500 and 1,000 ms.
- The supplied A2 configuration sets the rate limit to 3,000 Nm/s.

The forecast is generated from current and previous observations only. A future observation is used later by the evaluator solely as the actual target for scoring.

## 3. Data and matching method

Two recorded A2 QNX advisor logs were supplied and evaluated:

| Log | Rows | Observed sample interval | Demand range |
|---|---:|---:|---:|
| `qnx_v095a2_hrt_adaptation_001.jsonl` | 480 | 50 ms | 203.75 to 1,600 Nm |
| `qnx_v095a2_hrt_60s_001.jsonl` | 1,200 | 50 ms | 219.625 to 262.663 Nm |

The forecasts are read from each row's `adaptive.forecast` object. For a forecast issued at model time `t`, the evaluator looks for an actual observation at the exact timestamp `t + horizon`. It does not interpolate, and it does not score a forecast when its exact future target is absent.

The evaluator also replays the predictor chronologically from the recorded demand and model timestamps, using the configured 3,000 Nm/s rate limit. All 16,800 logged forecast values (1,680 observations × 5 horizons × 2 methods) matched this causal replay within a 1e-9 numeric tolerance. This checks that the stored forecasts are reproduced from the current/past sequence; it is not a test of predictive generalization.

### Matched target counts

| Horizon | Adaptation log | 60-second log | Pooled matched forecasts per method |
|---:|---:|---:|---:|
| 50 ms | 479 | 1,199 | 1,678 |
| 100 ms | 478 | 1,198 | 1,676 |
| 250 ms | 475 | 1,195 | 1,670 |
| 500 ms | 470 | 1,190 | 1,660 |
| 1,000 ms | 460 | 1,180 | 1,640 |

The unmatched counts are the trailing observations for which the future timestamp is beyond the end of that log. No missing forecast values were found among matched targets.

## 4. Results by recorded profile

### Adaptation profile (480 rows)

| Horizon | Persistence MAE (Nm) | Bounded-trend MAE (Nm) |
|---:|---:|---:|
| 50 ms | 5.628914 | 0.160491 |
| 100 ms | 11.252615 | 0.381799 |
| 250 ms | 28.118421 | 1.414474 |
| 500 ms | 56.210106 | 4.388298 |
| 1,000 ms | 112.309783 | 15.217391 |

### 60-second profile (1,200 rows)

| Horizon | Persistence MAE (Nm) | Bounded-trend MAE (Nm) |
|---:|---:|---:|
| 50 ms | 0.035894 | 0.000067 |
| 100 ms | 0.071789 | 0.000153 |
| 250 ms | 0.179471 | 0.000525 |
| 500 ms | 0.358941 | 0.001518 |
| 1,000 ms | 0.717877 | 0.004916 |

The adaptation profile has much larger demand changes, so both forecast errors are larger. The 60-second profile changes gradually; bounded trend follows that smooth profile very closely. The very low error on this particular profile should not be generalized to abrupt or unseen driving sequences.

## 5. Interpretation

1. Persistence has increasing error as the forecast horizon increases because it assumes demand remains at its current value.
2. Bounded trend captures the recent rate of demand change and is substantially more accurate on both supplied logs.
3. The gap between methods becomes especially large at longer horizons in the changing adaptation profile.
4. The trend method is not guaranteed to be better in general. Sudden braking, torque sign changes, abrupt driver inputs, noisy measurements or a change in demand trend can make extrapolation wrong.

## 6. Limitations and open data

- These are two synthetic QNX advisor recordings, not physical-vehicle measurements.
- The supplied `QNX_test_data.zip` contains these 24-second adaptation and 60-second logs, but no S12/S13 offline advisor forecast JSONL was supplied. Therefore, the requested longer S12/S13 forecast evaluation remains pending until those advisor logs are provided or generated.
- Results are per recorded profile and are not an independent unseen-drive-cycle generalization study.
- No energy comparison was performed using the forecasts. Forecasts remain diagnostic/display data only, as required by the A2 handover.
- No MPC or prediction-based torque control was implemented.

## 7. Conclusion and recommendation

Retain the existing bounded-trend predictor for diagnostics/dashboard display for now. It beats persistence on both supplied logs and all five horizons. Do not connect it to torque control based on these results alone. Request the longer S12/S13 advisor logs and additional profiles with abrupt acceleration, braking, regeneration and sign transitions before making a broader claim about predictor quality.

## 8. Reproduction

From the A2 package root, with `target_evidence_A2` extracted as a sibling of `EVG_v0.9.5-A2`:

```powershell
python scripts\person_b_v095\evaluate_forecast_a2.py
```

Outputs:

- `build/person_b_v095/forecast_metrics_a2.csv` — per-log and pooled MAE/RMSE/bias and sample counts.
- `build/person_b_v095/forecast_scored_rows_a2.csv` — each forecast, exact future target and error for audit.

The script verifies the logged forecasts by replaying the existing predictor in chronological order before scoring.
