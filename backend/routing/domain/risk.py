from __future__ import annotations

import math
from typing import Optional

from .models import RiskAssessment, RiskLevel, WeatherSample

HEAVY_WIND_NO_TRAVEL_LBS = 30_000.0
MEDIUM_WIND_SEVERE_LBS = 40_000.0


def _sanitize_non_negative(value: float) -> float:
    if value is None or math.isnan(value) or math.isinf(value):
        return 0.0
    return max(0.0, float(value))


def classify_wind_base(wind_mph: float) -> RiskLevel:
    """Classify sustained wind speed (mph) using half-open thresholds:
    [0, 25) Low, [25, 35) Moderate, [35, 45) High, [45, 55) Severe, [55, inf) No Travel.
    """
    w = _sanitize_non_negative(wind_mph)
    if w >= 55.0:
        return RiskLevel.NO_TRAVEL
    if w >= 45.0:
        return RiskLevel.SEVERE
    if w >= 35.0:
        return RiskLevel.HIGH
    if w >= 25.0:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_rain(rain_in_hr: float) -> RiskLevel:
    """Classify rain rate (in/hr):
    [0, 0.10) Low, [0.10, 0.25) Moderate, [0.25, 0.50) High, [0.50, 1.00] Severe, >1.00 No Travel.
    """
    r = _sanitize_non_negative(rain_in_hr)
    if r > 1.00:
        return RiskLevel.NO_TRAVEL
    if r >= 0.50:
        return RiskLevel.SEVERE
    if r >= 0.25:
        return RiskLevel.HIGH
    if r >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow(snow_in_hr: float) -> RiskLevel:
    """Classify snowfall rate (in/hr):
    [0, 0.5) Low, [0.5, 1.0) Moderate, [1.0, 2.0) High, [2.0, 3.0] Severe, >3.0 No Travel.
    """
    s = _sanitize_non_negative(snow_in_hr)
    if s > 3.0:
        return RiskLevel.NO_TRAVEL
    if s >= 2.0:
        return RiskLevel.SEVERE
    if s >= 1.0:
        return RiskLevel.HIGH
    if s >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def apply_load_rules(
    wind_mph: float, load_weight_lbs: float
) -> tuple[RiskLevel, RiskLevel, Optional[str]]:
    """Apply truck load rules to wind risk.

    Rules:
    - >= 55 mph: No Travel for any load
    - 45-54 mph ([45, 55)) + > 30,000 lb: No Travel
    - 35-44 mph ([35, 45)) + > 40,000 lb: Severe
    """
    w = _sanitize_non_negative(wind_mph)
    load = _sanitize_non_negative(load_weight_lbs)
    base = classify_wind_base(w)

    if base == RiskLevel.SEVERE and load > HEAVY_WIND_NO_TRAVEL_LBS:
        reason = (
            f"Escalated Severe → No Travel: {w:.1f} mph wind with "
            f"{load:,.0f} lb load (> 30,000 lb)"
        )
        return base, RiskLevel.NO_TRAVEL, reason

    if base == RiskLevel.HIGH and load > MEDIUM_WIND_SEVERE_LBS:
        reason = (
            f"Escalated High → Severe: {w:.1f} mph wind with "
            f"{load:,.0f} lb load (> 40,000 lb)"
        )
        return base, RiskLevel.SEVERE, reason

    return base, base, None


def assess_risk(weather: WeatherSample, load_weight_lbs: float) -> RiskAssessment:
    """Compute combined checkpoint risk assessment taking load rules into account."""
    wind_base, wind_level, override_reason = apply_load_rules(
        weather.wind_mph, load_weight_lbs
    )
    rain_level = classify_rain(weather.rain_in_hr)
    snow_level = classify_snow(weather.snow_in_hr)

    candidates = [
        ("wind", wind_level),
        ("snow", snow_level),
        ("rain", rain_level),
    ]
    max_score = max(level.score for _, level in candidates)

    # Pick dominant hazard: prefer wind if it was escalated and matches max_score
    dominant = "wind"
    if wind_level.score == max_score and override_reason is not None:
        dominant = "wind"
    else:
        for name, level in candidates:
            if level.score == max_score:
                dominant = name
                break

    combined_level = next(
        level for level in (wind_level, rain_level, snow_level) if level.score == max_score
    )

    return RiskAssessment(
        level=combined_level,
        score=max_score,
        wind_level=wind_level,
        wind_base_level=wind_base,
        rain_level=rain_level,
        snow_level=snow_level,
        load_override_reason=override_reason,
        dominant_hazard=dominant,
    )
