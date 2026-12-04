# Battery Forecaster for Home Assistant

A self-learning Home Assistant custom integration (HACS-compatible) that forecasts **end-of-day home battery State of Charge (SoC)** and estimates **true hardware DC battery capacity (kWh)** from overnight charging cycles.

## Features

- **Hourly-Weighted Load Curve:** Models realistic daytime vs. evening load shapes (interpolated minute-by-minute) instead of a flat linear burn rate.
- **Weather-Aware:** Reads hourly temperature forecasts from any Home Assistant `weather` entity using configurable heating/cooling deadbands and slopes.
- **Solar Forecast Integration:** Automatically uses the median `estimate` attribute when paired with Solcast (or falls back to entity state for any remaining-kWh solar sensor).
- **Self-Learning Bias (EV-Adjusted):** Compares the 12:00 PM forecast against actual end-of-day SoC nightly via an EWMA bias tracker (`learned_bias_pct`) and rolling MAE, stripping out afternoon EV charging surprises so EV sessions don't pollute the house-load bias.
- **Time-Scaled Bias:** Scales `learned_bias_pct` proportionally to remaining load (`scaled_bias_pct`) so it fades cleanly to `0%` by end-of-day.
- **Optional Seasonal Load:** Date-bounded temporary load deduction (e.g., holiday lights or seasonal equipment) that activates and expires automatically.
- **Pure Hardware DC Capacity Estimator:** Automatically captures overnight DC energy across daily counter resets (immune to inverter clock drift) and estimates full usable DC capacity (`kWh`).
- **100% UI-Configured:** All entity IDs, thresholds, and schedules are configured via Home Assistant's Config Flow and Options Flow.

## Installation (HACS)

1. Open **HACS → Integrations → ⋮ → Custom repositories**.
2. Add this repository URL with category **Integration**.
3. Search for **Battery Forecaster** and click **Download**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & Services → Add Integration → Battery Forecaster** and select your entities.

## Sensors Created

- **`sensor.<name>_predicted_end_of_day_soc`** (`%`, `device_class: battery`): Updates every 15 minutes with attributes `wx_rem_drop_pct`, `seasonal_load_pct`, `remaining_solar_kwh`, `ev_allowance_pct`, `scaled_bias_pct`, `learned_bias_pct`, `rolling_mae_pct`, `days_scored`, and `last_noon_error_pct`.
- **`sensor.<name>_estimated_capacity`** (`kWh`, `device_class: energy_storage`, created when a hardware DC energy-to-battery sensor is selected): Measures full DC capacity from overnight charging cycles across midnight reset.

## Development & Testing

```bash
python3 -m unittest discover -s tests -v
```
