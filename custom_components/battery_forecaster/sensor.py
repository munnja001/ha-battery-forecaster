"""Sensor platform for Battery Forecaster."""

from __future__ import annotations

import logging
from datetime import datetime, time
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfEnergy
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    CONF_AUX_DETECT_THRESHOLD_WATTS,
    CONF_AUX_OVERRIDE_ENTITY,
    CONF_BASE_LOAD_PCT,
    CONF_BATTERY_SOC_ENTITY,
    CONF_BMS_DC_POWER_ENTITY,
    CONF_CAPACITY_MAX_KWH,
    CONF_CAPACITY_MEASURE_TIME,
    CONF_CAPACITY_MIN_DELTA_SOC,
    CONF_CAPACITY_MIN_KWH,
    CONF_CAPACITY_SNAPSHOT_TIME,
    CONF_COOL_DEADBAND_F,
    CONF_COOL_SLOPE_PCT_PER_F,
    CONF_DAY_END_HOUR,
    CONF_DAY_START_HOUR,
    CONF_DC_ENERGY_ENTITY,
    CONF_DEFAULT_CAPACITY_KWH,
    CONF_EV_AMPS_ENTITY,
    CONF_EV_CHARGING_PCT,
    CONF_EV_DONE_KWH,
    CONF_EV_ENERGY_ENTITY,
    CONF_EV_FADE_END_HOUR,
    CONF_EV_FADE_START_HOUR,
    CONF_EV_MIN_AMPS,
    CONF_EV_STANDBY_PCT,
    CONF_EV_STATUS_ENTITY,
    CONF_HEAT_DEADBAND_F,
    CONF_HEAT_SLOPE_PCT_PER_F,
    CONF_HOURLY_WEIGHTS,
    CONF_INVERTER_DC_POWER_ENTITY,
    CONF_INVERTER_EFFICIENCY,
    CONF_NAME,
    CONF_PREVIEW_START_HOUR,
    CONF_SEASONAL_ENABLED,
    CONF_SEASONAL_END_DATE,
    CONF_SEASONAL_START_DATE,
    CONF_SEASONAL_START_HOUR,
    CONF_SEASONAL_WATTS,
    CONF_SOLAR_DC_POWER_ENTITY,
    CONF_SOLAR_REMAINING_ENTITY,
    CONF_TARGET_SOC_ENTITY,
    CONF_WEATHER_ENTITY,
    CONF_WEEKEND_OFFSET_PCT,
    DEFAULT_AUX_DETECT_THRESHOLD_WATTS,
    DEFAULT_BASE_LOAD_PCT,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CAPACITY_MAX_KWH,
    DEFAULT_CAPACITY_MEASURE_TIME,
    DEFAULT_CAPACITY_MIN_DELTA_SOC,
    DEFAULT_CAPACITY_MIN_KWH,
    DEFAULT_CAPACITY_SNAPSHOT_TIME,
    DEFAULT_COOL_DEADBAND_F,
    DEFAULT_COOL_SLOPE_PCT_PER_F,
    DEFAULT_DAY_END_HOUR,
    DEFAULT_DAY_START_HOUR,
    DEFAULT_EV_CHARGING_PCT,
    DEFAULT_EV_DONE_KWH,
    DEFAULT_EV_FADE_END_HOUR,
    DEFAULT_EV_FADE_START_HOUR,
    DEFAULT_EV_MIN_AMPS,
    DEFAULT_EV_STANDBY_PCT,
    DEFAULT_HEAT_DEADBAND_F,
    DEFAULT_HEAT_SLOPE_PCT_PER_F,
    DEFAULT_HOURLY_WEIGHTS,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_NAME,
    DEFAULT_PREVIEW_START_HOUR,
    DEFAULT_SEASONAL_ENABLED,
    DEFAULT_SEASONAL_END_DATE,
    DEFAULT_SEASONAL_START_DATE,
    DEFAULT_SEASONAL_START_HOUR,
    DEFAULT_SEASONAL_WATTS,
    DEFAULT_WEEKEND_OFFSET_PCT,
    DOMAIN,
)
from .model import (
    ModelConfig,
    compute_dc_capacity_kwh,
    compute_external_dc_watts,
    compute_prediction,
    parse_hourly_weights,
    score_daily_forecast,
)

_LOGGER = logging.getLogger(__name__)


def _merged_cfg(entry: ConfigEntry) -> dict[str, Any]:
    return {**entry.data, **entry.options}


def _to_float(val: Any, default: float | None = None) -> float | None:
    if val is None or val in ("unknown", "unavailable", ""):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_hms(val: Any, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(val, time):
        return (val.hour, val.minute, val.second)
    if isinstance(val, str):
        parts = val.split(":")
        try:
            h = int(parts[0])
            m = int(parts[1]) if len(parts) > 1 else 0
            s = int(parts[2]) if len(parts) > 2 else 0
            return (h, m, s)
        except ValueError:
            return fallback
    return fallback


def _build_model_config(cfg: dict[str, Any]) -> ModelConfig:
    day_start = int(cfg.get(CONF_DAY_START_HOUR, DEFAULT_DAY_START_HOUR))
    day_end = int(cfg.get(CONF_DAY_END_HOUR, DEFAULT_DAY_END_HOUR))
    n_hours = max(1, day_end - day_start)
    weights = parse_hourly_weights(cfg.get(CONF_HOURLY_WEIGHTS, DEFAULT_HOURLY_WEIGHTS), n_hours)

    return ModelConfig(
        preview_start_hour=int(cfg.get(CONF_PREVIEW_START_HOUR, DEFAULT_PREVIEW_START_HOUR)),
        day_start_hour=day_start,
        day_end_hour=day_end,
        default_capacity_kwh=float(cfg.get(CONF_DEFAULT_CAPACITY_KWH, DEFAULT_CAPACITY_KWH)),
        inverter_efficiency=float(cfg.get(CONF_INVERTER_EFFICIENCY, DEFAULT_INVERTER_EFFICIENCY)),
        base_load_pct=float(cfg.get(CONF_BASE_LOAD_PCT, DEFAULT_BASE_LOAD_PCT)),
        weekend_offset_pct=float(cfg.get(CONF_WEEKEND_OFFSET_PCT, DEFAULT_WEEKEND_OFFSET_PCT)),
        heat_deadband_f=float(cfg.get(CONF_HEAT_DEADBAND_F, DEFAULT_HEAT_DEADBAND_F)),
        cool_deadband_f=float(cfg.get(CONF_COOL_DEADBAND_F, DEFAULT_COOL_DEADBAND_F)),
        heat_slope_pct_per_f=float(cfg.get(CONF_HEAT_SLOPE_PCT_PER_F, DEFAULT_HEAT_SLOPE_PCT_PER_F)),
        cool_slope_pct_per_f=float(cfg.get(CONF_COOL_SLOPE_PCT_PER_F, DEFAULT_COOL_SLOPE_PCT_PER_F)),
        hourly_weights=weights,
        ev_standby_pct=float(cfg.get(CONF_EV_STANDBY_PCT, DEFAULT_EV_STANDBY_PCT)),
        ev_charging_pct=float(cfg.get(CONF_EV_CHARGING_PCT, DEFAULT_EV_CHARGING_PCT)),
        ev_fade_start_hour=float(cfg.get(CONF_EV_FADE_START_HOUR, DEFAULT_EV_FADE_START_HOUR)),
        ev_fade_end_hour=float(cfg.get(CONF_EV_FADE_END_HOUR, DEFAULT_EV_FADE_END_HOUR)),
        ev_min_amps=float(cfg.get(CONF_EV_MIN_AMPS, DEFAULT_EV_MIN_AMPS)),
        ev_done_kwh=float(cfg.get(CONF_EV_DONE_KWH, DEFAULT_EV_DONE_KWH)),
        seasonal_enabled=bool(cfg.get(CONF_SEASONAL_ENABLED, DEFAULT_SEASONAL_ENABLED)),
        seasonal_start_date=str(cfg.get(CONF_SEASONAL_START_DATE, DEFAULT_SEASONAL_START_DATE) or ""),
        seasonal_end_date=str(cfg.get(CONF_SEASONAL_END_DATE, DEFAULT_SEASONAL_END_DATE) or ""),
        seasonal_watts=float(cfg.get(CONF_SEASONAL_WATTS, DEFAULT_SEASONAL_WATTS)),
        seasonal_start_hour=float(cfg.get(CONF_SEASONAL_START_HOUR, DEFAULT_SEASONAL_START_HOUR)),
        aux_detect_threshold_watts=float(
            cfg.get(CONF_AUX_DETECT_THRESHOLD_WATTS, DEFAULT_AUX_DETECT_THRESHOLD_WATTS)
        ),
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Battery Forecaster sensors."""
    cfg = _merged_cfg(entry)
    entities: list[RestoreSensor] = []

    capacity_sensor: BatteryEstimatedCapacitySensor | None = None
    if cfg.get(CONF_DC_ENERGY_ENTITY):
        capacity_sensor = BatteryEstimatedCapacitySensor(hass, entry)
        entities.append(capacity_sensor)

    hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})["capacity_sensor"] = capacity_sensor
    predictor_sensor = BatteryPredictedEodSocSensor(hass, entry, capacity_sensor)
    entities.append(predictor_sensor)

    async_add_entities(entities, update_before_add=False)


class BatteryEstimatedCapacitySensor(RestoreSensor):
    """Estimates full battery DC capacity (kWh) from overnight DC charge across midnight reset."""

    _attr_has_entity_name = True
    _attr_name = "Estimated Capacity"
    _attr_device_class = SensorDeviceClass.ENERGY_STORAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:battery-heart-variant"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._entry = entry
        self._cfg = _merged_cfg(entry)
        self._attr_unique_id = f"{entry.entry_id}_estimated_capacity_kwh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._cfg.get(CONF_NAME, DEFAULT_NAME),
            manufacturer="Battery Forecaster",
            model="Self-Learning SoC & Capacity Estimator",
        )
        self._attr_native_value: float | None = float(
            self._cfg.get(CONF_DEFAULT_CAPACITY_KWH, DEFAULT_CAPACITY_KWH)
        )
        self._start_soc: float | None = None
        self._start_kwh: float | None = None
        self._pre_reset_kwh: float = 0.0
        self._last_measured: str = "pending"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "start_soc": self._start_soc,
            "start_kwh": self._start_kwh,
            "pre_reset_kwh": self._pre_reset_kwh,
            "last_measured": self._last_measured,
        }

    async def async_added_to_hass(self) -> None:
        """Restore prior state and register snapshot/reset/measure listeners."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        last_data = await self.async_get_last_sensor_data()
        if last_data and last_data.native_value is not None:
            val = _to_float(last_data.native_value)
            if val is not None:
                self._attr_native_value = val
        if last_state and last_state.attributes:
            attrs = last_state.attributes
            self._start_soc = _to_float(attrs.get("start_soc"))
            self._start_kwh = _to_float(attrs.get("start_kwh"))
            self._pre_reset_kwh = _to_float(attrs.get("pre_reset_kwh"), 0.0) or 0.0
            self._last_measured = str(attrs.get("last_measured", "pending"))

        snap_h, snap_m, snap_s = _parse_hms(
            self._cfg.get(CONF_CAPACITY_SNAPSHOT_TIME, DEFAULT_CAPACITY_SNAPSHOT_TIME), (22, 55, 0)
        )
        meas_h, meas_m, meas_s = _parse_hms(
            self._cfg.get(CONF_CAPACITY_MEASURE_TIME, DEFAULT_CAPACITY_MEASURE_TIME), (8, 55, 0)
        )

        self.async_on_remove(
            async_track_time_change(self.hass, self._handle_snapshot, hour=snap_h, minute=snap_m, second=snap_s)
        )
        self.async_on_remove(
            async_track_time_change(self.hass, self._handle_measure, hour=meas_h, minute=meas_m, second=meas_s)
        )
        dc_entity = self._cfg.get(CONF_DC_ENERGY_ENTITY)
        if dc_entity:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [dc_entity], self._handle_dc_change)
            )
        self.async_write_ha_state()

    @callback
    def _handle_snapshot(self, now: datetime) -> None:
        soc = _to_float(self._state_value(self._cfg.get(CONF_BATTERY_SOC_ENTITY)))
        kwh = _to_float(self._state_value(self._cfg.get(CONF_DC_ENERGY_ENTITY)))
        if soc is not None:
            self._start_soc = round(soc, 2)
        if kwh is not None:
            self._start_kwh = round(kwh, 2)
        self._pre_reset_kwh = 0.0
        self.async_write_ha_state()

    @callback
    def _handle_dc_change(self, event: Event) -> None:
        now = dt_util.now()
        if now.hour not in (23, 0):
            return
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if old_state is None or new_state is None:
            return
        old_val = _to_float(old_state.state)
        new_val = _to_float(new_state.state)
        if old_val is None or new_val is None or self._start_kwh is None:
            return
        if old_val > 1.0 and 0.0 <= new_val < 0.5:
            self._pre_reset_kwh = round(max(0.0, old_val - self._start_kwh), 2)
            self.async_write_ha_state()

    @callback
    def _handle_measure(self, now: datetime) -> None:
        end_soc = _to_float(self._state_value(self._cfg.get(CONF_BATTERY_SOC_ENTITY)))
        post_kwh = _to_float(self._state_value(self._cfg.get(CONF_DC_ENERGY_ENTITY)))
        if self._start_soc is None or end_soc is None or post_kwh is None:
            return

        est = compute_dc_capacity_kwh(
            start_soc=self._start_soc,
            end_soc=end_soc,
            pre_reset_kwh=self._pre_reset_kwh,
            post_reset_kwh=post_kwh,
            min_delta_soc=float(self._cfg.get(CONF_CAPACITY_MIN_DELTA_SOC, DEFAULT_CAPACITY_MIN_DELTA_SOC)),
            min_kwh=float(self._cfg.get(CONF_CAPACITY_MIN_KWH, DEFAULT_CAPACITY_MIN_KWH)),
            max_kwh=float(self._cfg.get(CONF_CAPACITY_MAX_KWH, DEFAULT_CAPACITY_MAX_KWH)),
        )
        if est is not None:
            self._attr_native_value = est
            self._last_measured = dt_util.now().strftime("%Y-%m-%d %H:%M")
            self.async_write_ha_state()

    def _state_value(self, entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        return st.state if st is not None else None


class BatteryPredictedEodSocSensor(RestoreSensor):
    """Self-learning predicted end-of-day battery SoC sensor."""

    _attr_has_entity_name = True
    _attr_name = "Predicted End-of-Day SoC"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:battery-clock-outline"

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        capacity_sensor: BatteryEstimatedCapacitySensor | None,
    ) -> None:
        self.hass = hass
        self._entry = entry
        self._cfg = _merged_cfg(entry)
        self._model = _build_model_config(self._cfg)
        self._capacity_sensor = capacity_sensor
        self._attr_unique_id = f"{entry.entry_id}_predicted_eod_soc"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._cfg.get(CONF_NAME, DEFAULT_NAME),
            manufacturer="Battery Forecaster",
            model="Self-Learning SoC & Capacity Estimator",
        )

        self._attr_native_value: int | None = None
        self._wx_rem_drop_pct: float = 0.0
        self._seasonal_load_pct: float = 0.0
        self._remaining_solar_kwh: float = 0.0
        self._ev_allowance_pct: float = 0.0
        self._aux_charge_credit_pct: float = 0.0
        self._aux_charge_watts: float = 0.0
        self._aux_charge_kwh_today: float = 0.0
        self._aux_charge_kwh_pm: float = 0.0
        self._manual_override_today: bool = False
        self._last_scoring_status: str = "pending"
        self._scaled_bias_pct: float = 0.0

        self._ev_kwh_9am: float | None = None
        self._ev_kwh_12pm: float | None = None
        self._ev_allow_12pm: float = 0.0
        self._pred_12pm: float | None = None
        self._last_noon_error_pct: float | None = None
        self._learned_bias_pct: float = 0.0
        self._rolling_mae_pct: float | None = None
        self._days_scored: int = 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "wx_rem_drop_pct": self._wx_rem_drop_pct,
            "seasonal_load_pct": self._seasonal_load_pct,
            "holiday_lights_pct": self._seasonal_load_pct,
            "remaining_solar_kwh": self._remaining_solar_kwh,
            "ev_allowance_pct": self._ev_allowance_pct,
            "aux_charge_active": bool(self._aux_charge_watts > 0.0 or self._is_manual_override_on()),
            "aux_charge_watts": round(self._aux_charge_watts, 0),
            "aux_charge_kwh_today": round(self._aux_charge_kwh_today, 2),
            "aux_charge_kwh_pm": round(self._aux_charge_kwh_pm, 2),
            "aux_charge_credit_pct": self._aux_charge_credit_pct,
            "scaled_bias_pct": self._scaled_bias_pct,
            "ev_kwh_9am": self._ev_kwh_9am,
            "ev_kwh_12pm": self._ev_kwh_12pm,
            "ev_allow_12pm": self._ev_allow_12pm,
            "pred_12pm": self._pred_12pm,
            "last_noon_error_pct": self._last_noon_error_pct,
            "last_scoring_status": self._last_scoring_status,
            "learned_bias_pct": self._learned_bias_pct,
            "rolling_mae_pct": self._rolling_mae_pct,
            "days_scored": self._days_scored,
        }

    async def async_added_to_hass(self) -> None:
        """Restore self-learning state and schedule 1-min aux, 15-min predict, & EOD score."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        last_data = await self.async_get_last_sensor_data()
        if last_data and last_data.native_value is not None:
            val = _to_float(last_data.native_value)
            if val is not None:
                self._attr_native_value = int(round(val))
        if last_state and last_state.attributes:
            a = last_state.attributes
            self._ev_kwh_9am = _to_float(a.get("ev_kwh_9am"))
            self._ev_kwh_12pm = _to_float(a.get("ev_kwh_12pm"))
            self._ev_allow_12pm = _to_float(a.get("ev_allow_12pm"), 0.0) or 0.0
            self._pred_12pm = _to_float(a.get("pred_12pm"))
            self._last_noon_error_pct = _to_float(a.get("last_noon_error_pct"))
            self._learned_bias_pct = _to_float(a.get("learned_bias_pct"), 0.0) or 0.0
            self._rolling_mae_pct = _to_float(a.get("rolling_mae_pct"))
            self._days_scored = int(_to_float(a.get("days_scored"), 0) or 0)
            self._aux_charge_kwh_today = _to_float(a.get("aux_charge_kwh_today"), 0.0) or 0.0
            self._aux_charge_kwh_pm = _to_float(a.get("aux_charge_kwh_pm"), 0.0) or 0.0
            self._last_scoring_status = str(a.get("last_scoring_status", "pending"))

        self.async_on_remove(
            async_track_time_change(self.hass, self._handle_aux_sample, second=30)
        )
        self.async_on_remove(
            async_track_time_change(self.hass, self._async_predict_tick, minute=[0, 15, 30, 45], second=0)
        )
        self.async_on_remove(
            async_track_time_change(
                self.hass,
                self._async_score_tick,
                hour=self._model.day_end_hour,
                minute=0,
                second=5,
            )
        )
        await self._async_run_prediction(dt_util.now(), allow_snapshots=False)

    @callback
    def _handle_aux_sample(self, now: datetime) -> None:
        """Sample DC bus balance once per minute during daytime to integrate aux/V2L kWh."""
        local_now = dt_util.as_local(now)
        if not (self._model.day_start_hour <= local_now.hour < self._model.day_end_hour):
            self._aux_charge_watts = 0.0
            return

        if self._is_manual_override_on():
            self._manual_override_today = True

        aux_w = self._read_external_dc_watts()
        self._aux_charge_watts = aux_w
        if aux_w > 0.0:
            delta_kwh = (aux_w / 1000.0) / 60.0
            self._aux_charge_kwh_today += delta_kwh
            if local_now.hour >= 12:
                self._aux_charge_kwh_pm += delta_kwh

    async def _async_predict_tick(self, now: datetime) -> None:
        await self._async_run_prediction(now, allow_snapshots=True)

    async def _async_score_tick(self, now: datetime) -> None:
        soc = _to_float(self._state_value(self._cfg.get(CONF_BATTERY_SOC_ENTITY)))
        if soc is None or self._pred_12pm is None:
            return

        if self._manual_override_today or self._is_manual_override_on():
            self._last_scoring_status = "skipped_manual_override"
            self._attr_native_value = int(round(max(0.0, min(100.0, soc))))
            self.async_write_ha_state()
            return

        ev_now = _to_float(self._state_value(self._cfg.get(CONF_EV_ENERGY_ENTITY)), 0.0) or 0.0
        pm_ev_kwh = max(0.0, ev_now - self._ev_kwh_12pm) if self._ev_kwh_12pm is not None else 0.0

        res = score_daily_forecast(
            self._model,
            actual_eod_soc=soc,
            pred_12pm=self._pred_12pm,
            old_bias_pct=self._learned_bias_pct,
            old_mae_pct=self._rolling_mae_pct,
            old_days_scored=self._days_scored,
            capacity_kwh=self._current_capacity_kwh(),
            pm_ev_kwh=pm_ev_kwh,
            ev_allow_12pm=self._ev_allow_12pm,
            pm_aux_kwh=self._aux_charge_kwh_pm,
        )
        self._last_noon_error_pct = res.last_noon_error_pct
        self._learned_bias_pct = res.learned_bias_pct
        self._rolling_mae_pct = res.rolling_mae_pct
        self._days_scored = res.days_scored
        self._last_scoring_status = "scored_with_aux_adjustment" if self._aux_charge_kwh_pm > 0.1 else "scored"
        self._attr_native_value = int(round(max(0.0, min(100.0, soc))))
        self.async_write_ha_state()

    async def _async_run_prediction(self, now: datetime, allow_snapshots: bool) -> None:
        local_now = dt_util.as_local(now)
        hr = local_now.hour + (local_now.minute / 60.0)
        today_iso = local_now.strftime("%Y-%m-%d")

        soc = _to_float(self._state_value(self._cfg.get(CONF_BATTERY_SOC_ENTITY)))
        if soc is None:
            return

        ev_energy_entity = self._cfg.get(CONF_EV_ENERGY_ENTITY)
        ev_now = _to_float(self._state_value(ev_energy_entity), 0.0) or 0.0

        if allow_snapshots and local_now.hour == self._model.day_start_hour and local_now.minute == 0:
            self._aux_charge_kwh_today = 0.0
            self._aux_charge_kwh_pm = 0.0
            self._manual_override_today = self._is_manual_override_on()
            if ev_energy_entity:
                self._ev_kwh_9am = round(ev_now, 2)

        is_preview = hr < self._model.day_start_hour
        start_hr = self._model.day_start_hour if is_preview else local_now.hour
        avg_temp = await self._async_get_avg_temp_f(today_iso, start_hr, self._model.day_end_hour)

        target_soc = _to_float(self._state_value(self._cfg.get(CONF_TARGET_SOC_ENTITY)))
        rem_solar = self._read_remaining_solar_kwh()

        ev_status_entity = self._cfg.get(CONF_EV_STATUS_ENTITY)
        ev_amps_entity = self._cfg.get(CONF_EV_AMPS_ENTITY)
        ev_configured = bool(ev_status_entity or ev_energy_entity)
        ev_status = (self._state_value(ev_status_entity) or "").lower()
        ev_is_charging = ev_status == "charging"
        ev_amps = _to_float(self._state_value(ev_amps_entity)) if ev_amps_entity else None
        daytime_ev = max(0.0, ev_now - self._ev_kwh_9am) if self._ev_kwh_9am is not None else 0.0

        aux_w = 0.0 if (is_preview or hr >= self._model.day_end_hour) else self._read_external_dc_watts()
        self._aux_charge_watts = aux_w

        result = compute_prediction(
            self._model,
            today_iso=today_iso,
            hour_float=hr,
            is_weekend=local_now.weekday() in (5, 6),
            current_soc=soc,
            target_soc=target_soc,
            avg_temp_f=avg_temp,
            remaining_solar_kwh=rem_solar,
            capacity_kwh=self._current_capacity_kwh(),
            learned_bias_pct=self._learned_bias_pct,
            ev_configured=ev_configured,
            ev_is_charging=ev_is_charging,
            ev_amps=ev_amps,
            daytime_ev_kwh=daytime_ev,
            aux_charge_watts=aux_w,
        )

        self._attr_native_value = result.predicted_soc
        self._wx_rem_drop_pct = result.wx_rem_drop_pct
        self._seasonal_load_pct = result.seasonal_load_pct
        self._remaining_solar_kwh = result.remaining_solar_kwh
        self._ev_allowance_pct = result.ev_allowance_pct
        self._aux_charge_credit_pct = result.aux_charge_credit_pct
        self._scaled_bias_pct = result.scaled_bias_pct

        if allow_snapshots and local_now.hour == 12 and local_now.minute == 0:
            self._pred_12pm = float(result.predicted_soc)
            self._ev_allow_12pm = result.ev_allowance_pct
            if ev_energy_entity:
                self._ev_kwh_12pm = round(ev_now, 2)

        self.async_write_ha_state()

    def _read_external_dc_watts(self) -> float:
        inv_ent = self._cfg.get(CONF_INVERTER_DC_POWER_ENTITY)
        bms_ent = self._cfg.get(CONF_BMS_DC_POWER_ENTITY)
        if not (inv_ent and bms_ent):
            return 0.0
        inv_w = _to_float(self._state_value(inv_ent))
        bms_w = _to_float(self._state_value(bms_ent))
        if inv_w is None or bms_w is None:
            return 0.0
        sol_ent = self._cfg.get(CONF_SOLAR_DC_POWER_ENTITY)
        sol_w = _to_float(self._state_value(sol_ent), 0.0) if sol_ent else 0.0
        return compute_external_dc_watts(
            bms_dc_watts=bms_w,
            inverter_dc_watts=inv_w,
            solar_dc_watts=sol_w or 0.0,
            threshold_watts=self._model.aux_detect_threshold_watts,
        )

    def _is_manual_override_on(self) -> bool:
        ent = self._cfg.get(CONF_AUX_OVERRIDE_ENTITY)
        if not ent:
            return False
        return (self._state_value(ent) or "").lower() == "on"

    async def _async_get_avg_temp_f(self, today_iso: str, start_hr: int, end_hr: int) -> float:
        weather_entity = self._cfg.get(CONF_WEATHER_ENTITY)
        if not weather_entity:
            return 68.0

        temps: list[float] = []
        try:
            resp = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": weather_entity, "type": "hourly"},
                blocking=True,
                return_response=True,
            )
            fc = (resp or {}).get(weather_entity, {}).get("forecast", [])
            for item in fc:
                dt_raw = item.get("datetime")
                t_val = _to_float(item.get("temperature"))
                if not dt_raw or t_val is None:
                    continue
                parsed = dt_util.parse_datetime(dt_raw)
                if parsed is None:
                    continue
                local_dt = dt_util.as_local(parsed)
                if local_dt.strftime("%Y-%m-%d") == today_iso and start_hr <= local_dt.hour < end_hr:
                    temps.append(t_val)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Weather forecast fetch failed for %s: %s", weather_entity, err)

        if temps:
            return sum(temps) / len(temps)

        st = self.hass.states.get(weather_entity)
        if st is not None:
            cur_t = _to_float(st.attributes.get("temperature"))
            if cur_t is not None:
                return cur_t
        return 68.0

    def _read_remaining_solar_kwh(self) -> float:
        sol_entity = self._cfg.get(CONF_SOLAR_REMAINING_ENTITY)
        if not sol_entity:
            return 0.0
        st = self.hass.states.get(sol_entity)
        if st is None:
            return 0.0
        # Prefer Solcast median 'estimate' attribute if present, falling back to state
        med = _to_float(st.attributes.get("estimate"))
        if med is not None:
            return max(0.0, med)
        return max(0.0, _to_float(st.state, 0.0) or 0.0)

    def _current_capacity_kwh(self) -> float:
        if self._capacity_sensor is not None and self._capacity_sensor.native_value is not None:
            return float(self._capacity_sensor.native_value)
        return self._model.default_capacity_kwh

    def _state_value(self, entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        return st.state if st is not None else None
