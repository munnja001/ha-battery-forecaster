"""Config flow and options flow for Battery Forecaster."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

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


def _entity_schema(defaults: dict[str, Any], include_name: bool = True) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME))] = selector.TextSelector()

    fields[
        vol.Required(
            CONF_BATTERY_SOC_ENTITY,
            description={"suggested_value": defaults.get(CONF_BATTERY_SOC_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    fields[
        vol.Required(
            CONF_WEATHER_ENTITY,
            description={"suggested_value": defaults.get(CONF_WEATHER_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="weather"))

    fields[
        vol.Optional(
            CONF_SOLAR_REMAINING_ENTITY,
            description={"suggested_value": defaults.get(CONF_SOLAR_REMAINING_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    fields[
        vol.Optional(
            CONF_TARGET_SOC_ENTITY,
            description={"suggested_value": defaults.get(CONF_TARGET_SOC_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain=["input_text", "input_number", "sensor"]))

    fields[
        vol.Optional(
            CONF_EV_STATUS_ENTITY,
            description={"suggested_value": defaults.get(CONF_EV_STATUS_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    fields[
        vol.Optional(
            CONF_EV_AMPS_ENTITY,
            description={"suggested_value": defaults.get(CONF_EV_AMPS_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain=["number", "sensor", "input_number"]))

    fields[
        vol.Optional(
            CONF_EV_ENERGY_ENTITY,
            description={"suggested_value": defaults.get(CONF_EV_ENERGY_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    fields[
        vol.Optional(
            CONF_DC_ENERGY_ENTITY,
            description={"suggested_value": defaults.get(CONF_DC_ENERGY_ENTITY)},
        )
    ] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))

    return vol.Schema(fields)


def _model_schema(defaults: dict[str, Any]) -> vol.Schema:
    num = lambda lo, hi, step: selector.NumberSelector(
        selector.NumberSelectorConfig(min=lo, max=hi, step=step, mode=selector.NumberSelectorMode.BOX)
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_DEFAULT_CAPACITY_KWH,
                default=defaults.get(CONF_DEFAULT_CAPACITY_KWH, DEFAULT_CAPACITY_KWH),
            ): num(1.0, 200.0, 0.1),
            vol.Required(
                CONF_INVERTER_EFFICIENCY,
                default=defaults.get(CONF_INVERTER_EFFICIENCY, DEFAULT_INVERTER_EFFICIENCY),
            ): num(0.70, 1.00, 0.01),
            vol.Required(
                CONF_BASE_LOAD_PCT,
                default=defaults.get(CONF_BASE_LOAD_PCT, DEFAULT_BASE_LOAD_PCT),
            ): num(10.0, 120.0, 0.5),
            vol.Required(
                CONF_WEEKEND_OFFSET_PCT,
                default=defaults.get(CONF_WEEKEND_OFFSET_PCT, DEFAULT_WEEKEND_OFFSET_PCT),
            ): num(-30.0, 30.0, 0.5),
            vol.Required(
                CONF_HEAT_DEADBAND_F,
                default=defaults.get(CONF_HEAT_DEADBAND_F, DEFAULT_HEAT_DEADBAND_F),
            ): num(40.0, 75.0, 1.0),
            vol.Required(
                CONF_COOL_DEADBAND_F,
                default=defaults.get(CONF_COOL_DEADBAND_F, DEFAULT_COOL_DEADBAND_F),
            ): num(65.0, 90.0, 1.0),
            vol.Required(
                CONF_HEAT_SLOPE_PCT_PER_F,
                default=defaults.get(CONF_HEAT_SLOPE_PCT_PER_F, DEFAULT_HEAT_SLOPE_PCT_PER_F),
            ): num(0.0, 5.0, 0.05),
            vol.Required(
                CONF_COOL_SLOPE_PCT_PER_F,
                default=defaults.get(CONF_COOL_SLOPE_PCT_PER_F, DEFAULT_COOL_SLOPE_PCT_PER_F),
            ): num(0.0, 5.0, 0.05),
            vol.Required(
                CONF_HOURLY_WEIGHTS,
                default=defaults.get(CONF_HOURLY_WEIGHTS, DEFAULT_HOURLY_WEIGHTS),
            ): selector.TextSelector(),
            vol.Required(
                CONF_PREVIEW_START_HOUR,
                default=defaults.get(CONF_PREVIEW_START_HOUR, DEFAULT_PREVIEW_START_HOUR),
            ): num(0, 12, 1),
            vol.Required(
                CONF_DAY_START_HOUR,
                default=defaults.get(CONF_DAY_START_HOUR, DEFAULT_DAY_START_HOUR),
            ): num(5, 14, 1),
            vol.Required(
                CONF_DAY_END_HOUR,
                default=defaults.get(CONF_DAY_END_HOUR, DEFAULT_DAY_END_HOUR),
            ): num(16, 23, 1),
            vol.Required(
                CONF_EV_STANDBY_PCT,
                default=defaults.get(CONF_EV_STANDBY_PCT, DEFAULT_EV_STANDBY_PCT),
            ): num(0.0, 40.0, 0.5),
            vol.Required(
                CONF_EV_CHARGING_PCT,
                default=defaults.get(CONF_EV_CHARGING_PCT, DEFAULT_EV_CHARGING_PCT),
            ): num(0.0, 50.0, 0.5),
            vol.Required(
                CONF_EV_FADE_START_HOUR,
                default=defaults.get(CONF_EV_FADE_START_HOUR, DEFAULT_EV_FADE_START_HOUR),
            ): num(9.0, 20.0, 0.5),
            vol.Required(
                CONF_EV_FADE_END_HOUR,
                default=defaults.get(CONF_EV_FADE_END_HOUR, DEFAULT_EV_FADE_END_HOUR),
            ): num(10.0, 21.0, 0.5),
            vol.Required(
                CONF_EV_MIN_AMPS,
                default=defaults.get(CONF_EV_MIN_AMPS, DEFAULT_EV_MIN_AMPS),
            ): num(0.0, 80.0, 1.0),
            vol.Required(
                CONF_EV_DONE_KWH,
                default=defaults.get(CONF_EV_DONE_KWH, DEFAULT_EV_DONE_KWH),
            ): num(0.1, 30.0, 0.1),
            vol.Required(
                CONF_SEASONAL_ENABLED,
                default=defaults.get(CONF_SEASONAL_ENABLED, DEFAULT_SEASONAL_ENABLED),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_SEASONAL_START_DATE,
                default=defaults.get(CONF_SEASONAL_START_DATE, DEFAULT_SEASONAL_START_DATE),
            ): selector.TextSelector(),
            vol.Optional(
                CONF_SEASONAL_END_DATE,
                default=defaults.get(CONF_SEASONAL_END_DATE, DEFAULT_SEASONAL_END_DATE),
            ): selector.TextSelector(),
            vol.Required(
                CONF_SEASONAL_WATTS,
                default=defaults.get(CONF_SEASONAL_WATTS, DEFAULT_SEASONAL_WATTS),
            ): num(0.0, 5000.0, 25.0),
            vol.Required(
                CONF_SEASONAL_START_HOUR,
                default=defaults.get(CONF_SEASONAL_START_HOUR, DEFAULT_SEASONAL_START_HOUR),
            ): num(9.0, 20.5, 0.05),
            vol.Required(
                CONF_CAPACITY_SNAPSHOT_TIME,
                default=defaults.get(CONF_CAPACITY_SNAPSHOT_TIME, DEFAULT_CAPACITY_SNAPSHOT_TIME),
            ): selector.TimeSelector(),
            vol.Required(
                CONF_CAPACITY_MEASURE_TIME,
                default=defaults.get(CONF_CAPACITY_MEASURE_TIME, DEFAULT_CAPACITY_MEASURE_TIME),
            ): selector.TimeSelector(),
            vol.Required(
                CONF_CAPACITY_MIN_DELTA_SOC,
                default=defaults.get(CONF_CAPACITY_MIN_DELTA_SOC, DEFAULT_CAPACITY_MIN_DELTA_SOC),
            ): num(15.0, 80.0, 5.0),
            vol.Required(
                CONF_CAPACITY_MIN_KWH,
                default=defaults.get(CONF_CAPACITY_MIN_KWH, DEFAULT_CAPACITY_MIN_KWH),
            ): num(1.0, 100.0, 1.0),
            vol.Required(
                CONF_CAPACITY_MAX_KWH,
                default=defaults.get(CONF_CAPACITY_MAX_KWH, DEFAULT_CAPACITY_MAX_KWH),
            ): num(5.0, 250.0, 1.0),
            vol.Optional(
                CONF_INVERTER_DC_POWER_ENTITY,
                description={"suggested_value": defaults.get(CONF_INVERTER_DC_POWER_ENTITY)},
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(
                CONF_BMS_DC_POWER_ENTITY,
                description={"suggested_value": defaults.get(CONF_BMS_DC_POWER_ENTITY)},
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(
                CONF_SOLAR_DC_POWER_ENTITY,
                description={"suggested_value": defaults.get(CONF_SOLAR_DC_POWER_ENTITY)},
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(
                CONF_AUX_OVERRIDE_ENTITY,
                description={"suggested_value": defaults.get(CONF_AUX_OVERRIDE_ENTITY)},
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain=["input_boolean", "binary_sensor"])),
            vol.Required(
                CONF_AUX_DETECT_THRESHOLD_WATTS,
                default=defaults.get(CONF_AUX_DETECT_THRESHOLD_WATTS, DEFAULT_AUX_DETECT_THRESHOLD_WATTS),
            ): num(50.0, 3000.0, 50.0),
        }
    )


class BatteryForecasterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Battery Forecaster."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 1: Select entities."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_model()

        return self.async_show_form(
            step_id="user",
            data_schema=_entity_schema(self._data, include_name=True),
        )

    async def async_step_model(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 2: Configure model parameters."""
        if user_input is not None:
            title = self._data.get(CONF_NAME, DEFAULT_NAME)
            return self.async_create_entry(title=title, data=self._data, options=user_input)

        return self.async_show_form(
            step_id="model",
            data_schema=_model_schema({}),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return BatteryForecasterOptionsFlow()


class BatteryForecasterOptionsFlow(OptionsFlow):
    """Handle options flow for Battery Forecaster."""

    def __init__(self) -> None:
        self._entities: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Step 1: Edit model & seasonal parameters."""
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            merged = {**self.config_entry.options, **user_input}
            return self.async_create_entry(title="", data=merged)

        return self.async_show_form(
            step_id="init",
            data_schema=_model_schema(current),
        )
