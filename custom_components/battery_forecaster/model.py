"""Pure-Python forecasting and DC capacity estimation models.

This module intentionally has zero Home Assistant dependencies so all math
can be unit-tested and backtested offline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ModelConfig:
    """Configuration parameters for the end-of-day SoC forecaster."""

    preview_start_hour: int = 6
    day_start_hour: int = 9
    day_end_hour: int = 21
    default_capacity_kwh: float = 15.0
    inverter_efficiency: float = 0.94
    base_load_pct: float = 50.0
    weekend_offset_pct: float = 0.0
    heat_deadband_f: float = 60.0
    cool_deadband_f: float = 75.0
    heat_slope_pct_per_f: float = 0.5
    cool_slope_pct_per_f: float = 0.5
    hourly_weights: tuple[float, ...] = (
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
        8.33,
    )
    ev_standby_pct: float = 0.0
    ev_charging_pct: float = 10.0
    ev_fade_start_hour: float = 12.0
    ev_fade_end_hour: float = 17.0
    ev_min_amps: float = 8.0
    ev_done_kwh: float = 2.0
    seasonal_enabled: bool = False
    seasonal_start_date: str = ""
    seasonal_end_date: str = ""
    seasonal_watts: float = 0.0
    seasonal_start_hour: float = 18.0
    aux_detect_threshold_watts: float = 300.0
    ewma_alpha: float = 0.15
    bias_clamp_pct: float = 15.0


@dataclass(frozen=True)
class PredictionResult:
    """Result of a single 15-minute end-of-day SoC prediction."""

    predicted_soc: int
    wx_rem_drop_pct: float
    seasonal_load_pct: float
    remaining_solar_kwh: float
    ev_allowance_pct: float
    aux_charge_credit_pct: float
    scaled_bias_pct: float
    rem_fraction: float


@dataclass(frozen=True)
class ScoreResult:
    """Result of nightly EV-adjusted and aux-adjusted forecast scoring."""

    last_noon_error_pct: float
    learned_bias_pct: float
    rolling_mae_pct: float
    days_scored: int
    pm_ev_pct: float
    pm_aux_pct: float


def compute_external_dc_watts(
    bms_dc_watts: float,
    inverter_dc_watts: float,
    solar_dc_watts: float = 0.0,
    threshold_watts: float = 300.0,
) -> float:
    """Detect unmeasured external DC charging power via DC bus balance.

    Uses Kirchhoff's current law on the DC bus:
        external_dc_watts = bms_dc_watts - inverter_dc_watts - max(0, solar_dc_watts)
    Returns 0.0 when below threshold_watts to ignore normal sensor jitter.
    """
    diff = bms_dc_watts - inverter_dc_watts - max(0.0, solar_dc_watts)
    return round(diff, 1) if diff >= threshold_watts else 0.0


def parse_hourly_weights(raw: str | tuple[float, ...] | list[float], n_hours: int) -> tuple[float, ...]:
    """Parse a comma-separated string or sequence into normalized hourly weights."""
    try:
        if isinstance(raw, str):
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            vals = [float(p) for p in parts]
        else:
            vals = [float(v) for v in raw]
    except (TypeError, ValueError):
        return tuple(1.0 / n_hours for _ in range(n_hours))

    if len(vals) != n_hours or sum(vals) <= 0 or any(v < 0 for v in vals):
        return tuple(1.0 / n_hours for _ in range(n_hours))

    total = sum(vals)
    return tuple(v / total for v in vals)


def build_remaining_table(
    day_start_hour: int,
    day_end_hour: int,
    hourly_weights: str | tuple[float, ...] | list[float],
) -> dict[int, float]:
    """Build a mapping from integer hour -> remaining fraction of day load."""
    n_hours = max(1, day_end_hour - day_start_hour)
    norm = parse_hourly_weights(hourly_weights, n_hours)
    table: dict[int, float] = {}
    rem = 1.0
    for idx, w in enumerate(norm):
        table[day_start_hour + idx] = round(max(0.0, rem), 6)
        rem -= w
    table[day_end_hour] = 0.0
    return table


def interpolate_remaining_fraction(
    hour_float: float,
    day_start_hour: int,
    day_end_hour: int,
    rem_table: Mapping[int, float],
) -> float:
    """Return remaining load fraction [0.0, 1.0] interpolated by minute."""
    if hour_float <= day_start_hour:
        return 1.0
    if hour_float >= day_end_hour:
        return 0.0
    h_int = int(hour_float)
    frac_m = hour_float - h_int
    start_val = rem_table.get(h_int, 0.0)
    end_val = rem_table.get(h_int + 1, 0.0)
    return max(0.0, min(1.0, start_val - (start_val - end_val) * frac_m))


def compute_ev_allowance(
    cfg: ModelConfig,
    hour_float: float,
    is_preview: bool,
    start_soc: float,
    ev_configured: bool,
    ev_is_charging: bool,
    ev_amps: float | None,
    daytime_ev_kwh: float,
) -> float:
    """Compute remaining daytime EV SoC allowance."""
    if not ev_configured:
        return 0.0
    if is_preview:
        return cfg.ev_standby_pct if start_soc < 100.0 else 0.0
    if ev_is_charging:
        return cfg.ev_charging_pct

    amps_ok = True if ev_amps is None else (ev_amps >= cfg.ev_min_amps)
    if hour_float < cfg.ev_fade_end_hour and amps_ok and daytime_ev_kwh < cfg.ev_done_kwh:
        if hour_float <= cfg.ev_fade_start_hour or cfg.ev_fade_end_hour <= cfg.ev_fade_start_hour:
            return cfg.ev_standby_pct
        fade_span = cfg.ev_fade_end_hour - cfg.ev_fade_start_hour
        return round(cfg.ev_standby_pct * (cfg.ev_fade_end_hour - hour_float) / fade_span, 1)
    return 0.0


def compute_seasonal_load_pct(
    cfg: ModelConfig,
    today_iso: str,
    hour_float: float,
    capacity_kwh: float,
) -> float:
    """Compute remaining SoC impact of an optional date-bounded seasonal load."""
    if not cfg.seasonal_enabled or cfg.seasonal_watts <= 0 or capacity_kwh <= 0:
        return 0.0
    if not (cfg.seasonal_start_date and cfg.seasonal_end_date):
        return 0.0
    if not (cfg.seasonal_start_date <= today_iso <= cfg.seasonal_end_date):
        return 0.0
    if hour_float < cfg.preview_start_hour or hour_float >= cfg.day_end_hour:
        return 0.0

    start_h = max(float(cfg.day_start_hour), cfg.seasonal_start_hour)
    if start_h >= cfg.day_end_hour:
        return 0.0
    rem_hours = (cfg.day_end_hour - start_h) if hour_float < start_h else (cfg.day_end_hour - hour_float)
    if rem_hours <= 0:
        return 0.0
    kw = cfg.seasonal_watts / 1000.0
    eff = max(0.5, cfg.inverter_efficiency)
    return round(((kw * rem_hours / eff) / capacity_kwh) * 100.0, 1)


def compute_prediction(
    cfg: ModelConfig,
    *,
    today_iso: str,
    hour_float: float,
    is_weekend: bool,
    current_soc: float,
    target_soc: float | None,
    avg_temp_f: float,
    remaining_solar_kwh: float,
    capacity_kwh: float,
    learned_bias_pct: float,
    ev_configured: bool = False,
    ev_is_charging: bool = False,
    ev_amps: float | None = None,
    daytime_ev_kwh: float = 0.0,
    aux_charge_watts: float = 0.0,
) -> PredictionResult:
    """Compute the predicted end-of-day battery SoC and breakdown."""
    if hour_float < cfg.preview_start_hour or hour_float >= cfg.day_end_hour:
        return PredictionResult(
            predicted_soc=int(round(max(0.0, min(100.0, current_soc)))),
            wx_rem_drop_pct=0.0,
            seasonal_load_pct=0.0,
            remaining_solar_kwh=0.0,
            ev_allowance_pct=0.0,
            aux_charge_credit_pct=0.0,
            scaled_bias_pct=0.0,
            rem_fraction=0.0,
        )

    is_preview = hour_float < cfg.day_start_hour
    start_soc = target_soc if (is_preview and target_soc is not None) else current_soc
    cap = capacity_kwh if capacity_kwh > 0 else cfg.default_capacity_kwh

    rem_table = build_remaining_table(cfg.day_start_hour, cfg.day_end_hour, cfg.hourly_weights)
    rem_frac = 1.0 if is_preview else interpolate_remaining_fraction(
        hour_float, cfg.day_start_hour, cfg.day_end_hour, rem_table
    )
    noon_ref = rem_table.get(12, 0.75) or 0.75

    hdd = max(0.0, cfg.heat_deadband_f - avg_temp_f)
    cdd = max(0.0, avg_temp_f - cfg.cool_deadband_f)
    wknd_adj = cfg.weekend_offset_pct if is_weekend else 0.0
    full_day_gross = cfg.base_load_pct + (cfg.heat_slope_pct_per_f * hdd) + (cfg.cool_slope_pct_per_f * cdd) + wknd_adj
    wx_rem_drop = round(max(0.0, full_day_gross * rem_frac), 1)

    seasonal_pct = compute_seasonal_load_pct(cfg, today_iso, hour_float, cap)
    ev_allow = compute_ev_allowance(
        cfg=cfg,
        hour_float=hour_float,
        is_preview=is_preview,
        start_soc=start_soc,
        ev_configured=ev_configured,
        ev_is_charging=ev_is_charging,
        ev_amps=ev_amps,
        daytime_ev_kwh=daytime_ev_kwh,
    )

    rem_sol = max(0.0, remaining_solar_kwh)
    solar_credit = (rem_sol / cap) * 100.0
    hrs_left = max(0.0, cfg.day_end_hour - hour_float)
    aux_credit = (
        round(((max(0.0, aux_charge_watts) / 1000.0) * hrs_left / cap) * 100.0, 1)
        if (not is_preview and aux_charge_watts > 0.0)
        else 0.0
    )
    scaled_bias = round(learned_bias_pct * (rem_frac / noon_ref), 1)

    est = start_soc - wx_rem_drop - seasonal_pct - ev_allow + solar_credit + aux_credit + scaled_bias
    clamped = int(round(max(0.0, min(100.0, est))))
    return PredictionResult(
        predicted_soc=clamped,
        wx_rem_drop_pct=wx_rem_drop,
        seasonal_load_pct=seasonal_pct,
        remaining_solar_kwh=round(rem_sol, 1),
        ev_allowance_pct=round(ev_allow, 1),
        aux_charge_credit_pct=aux_credit,
        scaled_bias_pct=scaled_bias,
        rem_fraction=round(rem_frac, 4),
    )


def score_daily_forecast(
    cfg: ModelConfig,
    *,
    actual_eod_soc: float,
    pred_12pm: float,
    old_bias_pct: float,
    old_mae_pct: float | None,
    old_days_scored: int,
    capacity_kwh: float,
    pm_ev_kwh: float = 0.0,
    ev_allow_12pm: float = 0.0,
    pm_aux_kwh: float = 0.0,
) -> ScoreResult:
    """Update EWMA bias and rolling MAE at end-of-day with EV & aux DC adjustments."""
    cap = capacity_kwh if capacity_kwh > 0 else cfg.default_capacity_kwh
    eff = max(0.5, cfg.inverter_efficiency)
    pm_ev_pct = ((max(0.0, pm_ev_kwh) / eff) / cap) * 100.0
    pm_aux_pct = (max(0.0, pm_aux_kwh) / cap) * 100.0

    raw_err = actual_eod_soc - pred_12pm
    adj_err = raw_err + (pm_ev_pct - ev_allow_12pm) - pm_aux_pct

    alpha = cfg.ewma_alpha
    new_bias = (1.0 - alpha) * old_bias_pct + alpha * adj_err
    new_bias = max(-cfg.bias_clamp_pct, min(cfg.bias_clamp_pct, new_bias))

    abs_err = abs(adj_err)
    new_mae = abs_err if old_mae_pct is None else ((1.0 - alpha) * old_mae_pct + alpha * abs_err)

    return ScoreResult(
        last_noon_error_pct=round(adj_err, 1),
        learned_bias_pct=round(new_bias, 2),
        rolling_mae_pct=round(new_mae, 1),
        days_scored=old_days_scored + 1,
        pm_ev_pct=round(pm_ev_pct, 1),
        pm_aux_pct=round(pm_aux_pct, 1),
    )


def compute_dc_capacity_kwh(
    start_soc: float,
    end_soc: float,
    pre_reset_kwh: float,
    post_reset_kwh: float,
    min_delta_soc: float = 40.0,
    min_kwh: float = 10.0,
    max_kwh: float = 40.0,
) -> float | None:
    """Estimate full battery DC capacity from an overnight charge across reset."""
    if start_soc < 0 or pre_reset_kwh < 0 or post_reset_kwh < 0:
        return None
    d_soc = end_soc - start_soc
    dc_kwh = pre_reset_kwh + post_reset_kwh
    if d_soc < min_delta_soc or dc_kwh <= 0:
        return None
    est = round(dc_kwh / (d_soc / 100.0), 2)
    if min_kwh <= est <= max_kwh:
        return est
    return None
