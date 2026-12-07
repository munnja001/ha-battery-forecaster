"""Constants for the Battery Forecaster integration."""

from __future__ import annotations

DOMAIN = "battery_forecaster"
PLATFORMS = ["sensor"]

# Entity config keys
CONF_NAME = "name"
CONF_BATTERY_SOC_ENTITY = "battery_soc_entity"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_SOLAR_REMAINING_ENTITY = "solar_remaining_entity"
CONF_TARGET_SOC_ENTITY = "target_soc_entity"
CONF_EV_STATUS_ENTITY = "ev_status_entity"
CONF_EV_AMPS_ENTITY = "ev_amps_entity"
CONF_EV_ENERGY_ENTITY = "ev_energy_entity"
CONF_DC_ENERGY_ENTITY = "dc_energy_entity"
CONF_INVERTER_DC_POWER_ENTITY = "inverter_dc_power_entity"
CONF_BMS_DC_POWER_ENTITY = "bms_dc_power_entity"
CONF_SOLAR_DC_POWER_ENTITY = "solar_dc_power_entity"
CONF_AUX_OVERRIDE_ENTITY = "aux_override_entity"
CONF_AUX_DETECT_THRESHOLD_WATTS = "aux_detect_threshold_watts"

# Schedule / window config keys
CONF_PREVIEW_START_HOUR = "preview_start_hour"
CONF_DAY_START_HOUR = "day_start_hour"
CONF_DAY_END_HOUR = "day_end_hour"
CONF_CAPACITY_SNAPSHOT_TIME = "capacity_snapshot_time"
CONF_CAPACITY_MEASURE_TIME = "capacity_measure_time"

# Model tuning keys
CONF_DEFAULT_CAPACITY_KWH = "default_capacity_kwh"
CONF_INVERTER_EFFICIENCY = "inverter_efficiency"
CONF_BASE_LOAD_PCT = "base_load_pct"
CONF_WEEKEND_OFFSET_PCT = "weekend_offset_pct"
CONF_HEAT_DEADBAND_F = "heat_deadband_f"
CONF_COOL_DEADBAND_F = "cool_deadband_f"
CONF_HEAT_SLOPE_PCT_PER_F = "heat_slope_pct_per_f"
CONF_COOL_SLOPE_PCT_PER_F = "cool_slope_pct_per_f"
CONF_HOURLY_WEIGHTS = "hourly_weights"

# EV allowance keys
CONF_EV_STANDBY_PCT = "ev_standby_pct"
CONF_EV_CHARGING_PCT = "ev_charging_pct"
CONF_EV_FADE_START_HOUR = "ev_fade_start_hour"
CONF_EV_FADE_END_HOUR = "ev_fade_end_hour"
CONF_EV_MIN_AMPS = "ev_min_amps"
CONF_EV_DONE_KWH = "ev_done_kwh"

# Seasonal / temporary load keys (e.g., holiday lights)
CONF_SEASONAL_ENABLED = "seasonal_enabled"
CONF_SEASONAL_START_DATE = "seasonal_start_date"
CONF_SEASONAL_END_DATE = "seasonal_end_date"
CONF_SEASONAL_WATTS = "seasonal_watts"
CONF_SEASONAL_START_HOUR = "seasonal_start_hour"

# Capacity estimator keys
CONF_CAPACITY_MIN_DELTA_SOC = "capacity_min_delta_soc"
CONF_CAPACITY_MIN_KWH = "capacity_min_kwh"
CONF_CAPACITY_MAX_KWH = "capacity_max_kwh"

# Defaults (generic, no personal data)
DEFAULT_NAME = "Home Battery"
DEFAULT_PREVIEW_START_HOUR = 6
DEFAULT_DAY_START_HOUR = 9
DEFAULT_DAY_END_HOUR = 21
DEFAULT_CAPACITY_SNAPSHOT_TIME = "22:55:00"
DEFAULT_CAPACITY_MEASURE_TIME = "08:55:00"

DEFAULT_CAPACITY_KWH = 15.0
DEFAULT_INVERTER_EFFICIENCY = 0.94
DEFAULT_BASE_LOAD_PCT = 50.0
DEFAULT_WEEKEND_OFFSET_PCT = 0.0
DEFAULT_HEAT_DEADBAND_F = 60.0
DEFAULT_COOL_DEADBAND_F = 75.0
DEFAULT_HEAT_SLOPE_PCT_PER_F = 0.5
DEFAULT_COOL_SLOPE_PCT_PER_F = 0.5

# 12 hourly load shares from day_start_hour to day_end_hour (uniform default)
DEFAULT_HOURLY_WEIGHTS = "8.33,8.33,8.33,8.33,8.33,8.33,8.33,8.33,8.33,8.33,8.33,8.33"

DEFAULT_EV_STANDBY_PCT = 0.0
DEFAULT_EV_CHARGING_PCT = 10.0
DEFAULT_EV_FADE_START_HOUR = 12.0
DEFAULT_EV_FADE_END_HOUR = 17.0
DEFAULT_EV_MIN_AMPS = 8.0
DEFAULT_EV_DONE_KWH = 2.0

DEFAULT_SEASONAL_ENABLED = False
DEFAULT_SEASONAL_START_DATE = ""
DEFAULT_SEASONAL_END_DATE = ""
DEFAULT_SEASONAL_WATTS = 0.0
DEFAULT_SEASONAL_START_HOUR = 18.0

DEFAULT_CAPACITY_MIN_DELTA_SOC = 40.0
DEFAULT_CAPACITY_MIN_KWH = 10.0
DEFAULT_CAPACITY_MAX_KWH = 40.0
DEFAULT_AUX_DETECT_THRESHOLD_WATTS = 300.0
