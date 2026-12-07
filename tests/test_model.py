"""Offline unit tests for Battery Forecaster pure-Python model."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

_MODEL_PATH = Path(__file__).resolve().parents[1] / "custom_components" / "battery_forecaster" / "model.py"
_SPEC = importlib.util.spec_from_file_location("battery_forecaster_model", _MODEL_PATH)
assert _SPEC is not None and _SPEC.loader is not None
model = importlib.util.module_from_spec(_SPEC)
import sys
sys.modules["battery_forecaster_model"] = model
_SPEC.loader.exec_module(model)

ModelConfig = model.ModelConfig
build_remaining_table = model.build_remaining_table
compute_dc_capacity_kwh = model.compute_dc_capacity_kwh
compute_external_dc_watts = model.compute_external_dc_watts
compute_prediction = model.compute_prediction
interpolate_remaining_fraction = model.interpolate_remaining_fraction
parse_hourly_weights = model.parse_hourly_weights
score_daily_forecast = model.score_daily_forecast


class TestBatteryForecasterModel(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = ModelConfig(
            default_capacity_kwh=20.0,
            base_load_pct=55.0,
            hourly_weights=(10.0, 7.0, 5.0, 6.0, 6.0, 6.0, 6.0, 9.0, 10.0, 10.0, 11.0, 14.0),
            ev_standby_pct=8.0,
            ev_charging_pct=12.0,
            ev_fade_start_hour=12.0,
            ev_fade_end_hour=16.5,
            seasonal_enabled=True,
            seasonal_start_date="2026-12-01",
            seasonal_end_date="2026-12-31",
            seasonal_watts=500.0,
            seasonal_start_hour=17.0,
        )

    def test_hourly_weights_and_interpolation(self) -> None:
        rem = build_remaining_table(9, 21, self.cfg.hourly_weights)
        self.assertAlmostEqual(rem[9], 1.0, places=3)
        self.assertAlmostEqual(rem[12], 0.78, places=2)
        self.assertAlmostEqual(rem[16], 0.54, places=2)
        self.assertAlmostEqual(rem[21], 0.0, places=3)

        # Midpoint between 16:00 and 17:00
        mid = interpolate_remaining_fraction(16.5, 9, 21, rem)
        self.assertAlmostEqual(mid, (rem[16] + rem[17]) / 2.0, places=4)

        # Invalid weight string falls back cleanly to uniform
        unif = parse_hourly_weights("bad,input", 12)
        self.assertEqual(len(unif), 12)
        self.assertAlmostEqual(sum(unif), 1.0, places=6)

    def test_off_peak_passthrough(self) -> None:
        res = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=22.0,
            is_weekend=False,
            current_soc=44.0,
            target_soc=95.0,
            avg_temp_f=60.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.85,
            learned_bias_pct=-3.0,
        )
        self.assertEqual(res.predicted_soc, 44)
        self.assertEqual(res.wx_rem_drop_pct, 0.0)
        self.assertEqual(res.scaled_bias_pct, 0.0)

    def test_seasonal_load_date_bounds(self) -> None:
        # Inside date window, before start hour (full 4.0h window)
        inside = compute_prediction(
            self.cfg,
            today_iso="2026-12-15",
            hour_float=12.0,
            is_weekend=False,
            current_soc=85.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=3.0,
            capacity_kwh=20.0,
            learned_bias_pct=0.0,
        )
        self.assertAlmostEqual(inside.seasonal_load_pct, 10.6, delta=0.2)

        # After start hour (19:00 -> 2h left)
        evening = compute_prediction(
            self.cfg,
            today_iso="2026-12-15",
            hour_float=19.0,
            is_weekend=False,
            current_soc=50.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=20.0,
            learned_bias_pct=0.0,
        )
        self.assertAlmostEqual(evening.seasonal_load_pct, 5.3, delta=0.2)

        # Day after end date -> 0%
        expired = compute_prediction(
            self.cfg,
            today_iso="2027-01-01",
            hour_float=12.0,
            is_weekend=False,
            current_soc=85.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=3.0,
            capacity_kwh=20.0,
            learned_bias_pct=0.0,
        )
        self.assertEqual(expired.seasonal_load_pct, 0.0)

    def test_bias_scales_down_by_evening(self) -> None:
        noon = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=12.0,
            is_weekend=False,
            current_soc=80.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.8,
            learned_bias_pct=-4.0,
        )
        late = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=20.5,
            is_weekend=False,
            current_soc=30.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.8,
            learned_bias_pct=-4.0,
        )
        self.assertAlmostEqual(noon.scaled_bias_pct, -4.0, delta=0.1)
        self.assertLess(abs(late.scaled_bias_pct), 0.5)

    def test_ev_standby_fade_and_charging(self) -> None:
        noon = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=12.0,
            is_weekend=False,
            current_soc=80.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.8,
            learned_bias_pct=0.0,
            ev_configured=True,
            ev_is_charging=False,
            ev_amps=16.0,
            daytime_ev_kwh=0.0,
        )
        self.assertEqual(noon.ev_allowance_pct, 8.0)

        mid_pm = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=14.25,
            is_weekend=False,
            current_soc=75.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.8,
            learned_bias_pct=0.0,
            ev_configured=True,
            ev_is_charging=False,
            ev_amps=16.0,
            daytime_ev_kwh=0.0,
        )
        self.assertAlmostEqual(mid_pm.ev_allowance_pct, 4.0, delta=0.1)

        charging = compute_prediction(
            self.cfg,
            today_iso="2026-12-03",
            hour_float=14.25,
            is_weekend=False,
            current_soc=75.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=18.8,
            learned_bias_pct=0.0,
            ev_configured=True,
            ev_is_charging=True,
            ev_amps=16.0,
            daytime_ev_kwh=0.5,
        )
        self.assertEqual(charging.ev_allowance_pct, 12.0)

    def test_ev_adjusted_scoring_cancels_ev_surprises(self) -> None:
        # Case A: Heavy afternoon EV (4.0 kWh ~= 22.6% SoC) vs 8% assumed -> actual 14.6% lower
        cap = 18.8
        pm_ev_kwh = 4.0
        pm_ev_pct = (pm_ev_kwh / 0.94 / cap) * 100.0
        heavy = score_daily_forecast(
            self.cfg,
            actual_eod_soc=40.0 - (pm_ev_pct - 8.0),
            pred_12pm=40.0,
            old_bias_pct=0.0,
            old_mae_pct=None,
            old_days_scored=0,
            capacity_kwh=cap,
            pm_ev_kwh=pm_ev_kwh,
            ev_allow_12pm=8.0,
        )
        self.assertAlmostEqual(heavy.last_noon_error_pct, 0.0, delta=0.1)
        self.assertAlmostEqual(heavy.learned_bias_pct, 0.0, delta=0.05)

        # Case B: Zero afternoon EV vs 8% assumed -> actual 8% higher
        zero = score_daily_forecast(
            self.cfg,
            actual_eod_soc=48.0,
            pred_12pm=40.0,
            old_bias_pct=0.0,
            old_mae_pct=None,
            old_days_scored=0,
            capacity_kwh=cap,
            pm_ev_kwh=0.0,
            ev_allow_12pm=8.0,
        )
        self.assertAlmostEqual(zero.last_noon_error_pct, 0.0, delta=0.1)
        self.assertAlmostEqual(zero.learned_bias_pct, 0.0, delta=0.05)

    def test_dc_capacity_across_midnight_reset(self) -> None:
        # 3.8 kWh pre-reset + 6.0 kWh post-reset = 9.8 kWh over 52% dSoC -> 18.85 kWh
        est = compute_dc_capacity_kwh(
            start_soc=43.0,
            end_soc=95.0,
            pre_reset_kwh=3.8,
            post_reset_kwh=6.0,
        )
        self.assertEqual(est, 18.85)

        # Too small dSoC -> None
        self.assertIsNone(compute_dc_capacity_kwh(70.0, 95.0, 1.0, 3.7))

    def test_external_dc_v2l_detection_and_scoring(self) -> None:
        # Active external DC charger (~1500W)
        self.assertEqual(compute_external_dc_watts(-300.0, -1800.0, 0.0, 300.0), 1500.0)
        # Normal sunny discharge (cancels out to 0W)
        self.assertEqual(compute_external_dc_watts(-400.0, -1500.0, 1100.0, 300.0), 0.0)
        # Overnight inverter charging (cancels out to 0W)
        self.assertEqual(compute_external_dc_watts(3500.0, 3500.0, 0.0, 300.0), 0.0)

        # Live prediction credits active aux DC watts over remaining hours
        res = compute_prediction(
            self.cfg,
            today_iso="2026-12-15",
            hour_float=19.0,
            is_weekend=False,
            current_soc=25.0,
            target_soc=95.0,
            avg_temp_f=68.0,
            remaining_solar_kwh=0.0,
            capacity_kwh=20.0,
            learned_bias_pct=0.0,
            aux_charge_watts=1500.0,
        )
        # 1.5 kW * 2h / 20 kWh = +15.0%
        self.assertAlmostEqual(res.aux_charge_credit_pct, 15.0, delta=0.1)

        # Nightly scoring strips out injected aux DC kWh so bias isn't fooled
        scored = score_daily_forecast(
            self.cfg,
            actual_eod_soc=30.0,
            pred_12pm=30.0,
            old_bias_pct=0.0,
            old_mae_pct=None,
            old_days_scored=0,
            capacity_kwh=20.0,
            pm_aux_kwh=3.0,  # +15% DC boost
        )
        self.assertAlmostEqual(scored.pm_aux_pct, 15.0, delta=0.1)
        self.assertAlmostEqual(scored.last_noon_error_pct, -15.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
