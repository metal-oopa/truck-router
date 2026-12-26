import pytest

from routing.domain.models import RiskLevel, WeatherSample
from routing.domain.risk import (
    apply_load_rules,
    assess_risk,
    classify_rain,
    classify_snow,
    classify_wind_base,
)


@pytest.mark.parametrize(
    "wind_mph,expected",
    [
        (-5.0, RiskLevel.LOW),
        (0.0, RiskLevel.LOW),
        (24.99, RiskLevel.LOW),
        (25.0, RiskLevel.MODERATE),
        (34.99, RiskLevel.MODERATE),
        (35.0, RiskLevel.HIGH),
        (44.99, RiskLevel.HIGH),
        (45.0, RiskLevel.SEVERE),
        (54.99, RiskLevel.SEVERE),
        (55.0, RiskLevel.NO_TRAVEL),
        (80.0, RiskLevel.NO_TRAVEL),
    ],
)
def test_classify_wind_base_boundaries(wind_mph, expected):
    assert classify_wind_base(wind_mph) == expected


@pytest.mark.parametrize(
    "rain_in,expected",
    [
        (-1.0, RiskLevel.LOW),
        (0.0, RiskLevel.LOW),
        (0.099, RiskLevel.LOW),
        (0.10, RiskLevel.MODERATE),
        (0.249, RiskLevel.MODERATE),
        (0.25, RiskLevel.HIGH),
        (0.499, RiskLevel.HIGH),
        (0.50, RiskLevel.SEVERE),
        (1.00, RiskLevel.SEVERE),
        (1.001, RiskLevel.NO_TRAVEL),
        (2.50, RiskLevel.NO_TRAVEL),
    ],
)
def test_classify_rain_boundaries(rain_in, expected):
    assert classify_rain(rain_in) == expected


@pytest.mark.parametrize(
    "snow_in,expected",
    [
        (0.0, RiskLevel.LOW),
        (0.49, RiskLevel.LOW),
        (0.50, RiskLevel.MODERATE),
        (0.99, RiskLevel.MODERATE),
        (1.00, RiskLevel.HIGH),
        (1.99, RiskLevel.HIGH),
        (2.00, RiskLevel.SEVERE),
        (3.00, RiskLevel.SEVERE),
        (3.01, RiskLevel.NO_TRAVEL),
    ],
)
def test_classify_snow_boundaries(snow_in, expected):
    assert classify_snow(snow_in) == expected


@pytest.mark.parametrize(
    "wind_mph,load_lbs,expected_base,expected_final,expects_override",
    [
        # >=55 mph is No Travel for ANY load (no escalation message because base is already No Travel)
        (55.0, 0, RiskLevel.NO_TRAVEL, RiskLevel.NO_TRAVEL, False),
        (60.0, 80_000, RiskLevel.NO_TRAVEL, RiskLevel.NO_TRAVEL, False),
        # 45-54 mph + >30,000 lb -> No Travel (strict >)
        (45.0, 30_000, RiskLevel.SEVERE, RiskLevel.SEVERE, False),
        (45.0, 30_001, RiskLevel.SEVERE, RiskLevel.NO_TRAVEL, True),
        (54.9, 45_000, RiskLevel.SEVERE, RiskLevel.NO_TRAVEL, True),
        (50.0, 20_000, RiskLevel.SEVERE, RiskLevel.SEVERE, False),
        # 35-44 mph + >40,000 lb -> Severe (strict >)
        (35.0, 40_000, RiskLevel.HIGH, RiskLevel.HIGH, False),
        (35.0, 40_001, RiskLevel.HIGH, RiskLevel.SEVERE, True),
        (44.9, 50_000, RiskLevel.HIGH, RiskLevel.SEVERE, True),
        (40.0, 35_000, RiskLevel.HIGH, RiskLevel.HIGH, False),
        # Lower wind unaffected even with very heavy load
        (34.9, 80_000, RiskLevel.MODERATE, RiskLevel.MODERATE, False),
    ],
)
def test_load_rules(wind_mph, load_lbs, expected_base, expected_final, expects_override):
    base, final, reason = apply_load_rules(wind_mph, load_lbs)
    assert base == expected_base
    assert final == expected_final
    assert (reason is not None) is expects_override


def test_assess_risk_combines_max_and_reports_override():
    w = WeatherSample(
        wind_mph=38.0,
        gust_mph=52.0,
        wind_dir_deg=270.0,
        rain_in_hr=0.12,
        snow_in_hr=0.0,
        temp_f=42.0,
    )
    result = assess_risk(w, load_weight_lbs=42_000)
    assert result.wind_base_level == RiskLevel.HIGH
    assert result.wind_level == RiskLevel.SEVERE
    assert result.rain_level == RiskLevel.MODERATE
    assert result.snow_level == RiskLevel.LOW
    assert result.level == RiskLevel.SEVERE
    assert result.score == 3
    assert result.dominant_hazard == "wind"
    assert "42,000 lb" in result.load_override_reason


def test_assess_risk_snow_overrides_lower_wind():
    w = WeatherSample(
        wind_mph=18.0,
        gust_mph=25.0,
        wind_dir_deg=10.0,
        rain_in_hr=0.0,
        snow_in_hr=3.5,
        temp_f=24.0,
    )
    result = assess_risk(w, load_weight_lbs=10_000)
    assert result.level == RiskLevel.NO_TRAVEL
    assert result.dominant_hazard == "snow"
    assert result.load_override_reason is None
