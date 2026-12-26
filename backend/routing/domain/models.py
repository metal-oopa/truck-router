from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class RiskLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"

    @property
    def score(self) -> int:
        return RISK_SCORES[self]

    @property
    def display_name(self) -> str:
        return RISK_LABELS[self]


RISK_SCORES: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MODERATE: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.SEVERE: 3,
    RiskLevel.NO_TRAVEL: 4,
}

RISK_LABELS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

RISK_ORDER: list[RiskLevel] = [
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
]


@dataclass(frozen=True)
class LatLon:
    lat: float
    lon: float


@dataclass(frozen=True)
class GeocodeResult:
    label: str
    lat: float
    lon: float
    city: str = ""
    state: str = ""
    country: str = ""


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: float
    gust_mph: float
    wind_dir_deg: float
    rain_in_hr: float
    snow_in_hr: float
    temp_f: float


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    score: int
    wind_level: RiskLevel
    wind_base_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_override_reason: Optional[str]
    dominant_hazard: str


@dataclass
class Checkpoint:
    index: int
    milepost: float
    segment_miles: float
    lat: float
    lon: float
    eta: datetime
    hours_from_departure: float
    weather: Optional[WeatherSample] = None
    risk: Optional[RiskAssessment] = None


@dataclass
class RouteSegment:
    start_mile: float
    end_mile: float
    risk: RiskLevel
    # GeoJSON coordinate order: [lon, lat]
    coordinates: list[list[float]] = field(default_factory=list)


@dataclass
class RawRoute:
    id: str
    label: str
    source: str  # "native_primary" | "native_alternative" | "waypoint_detour"
    # Internal coordinate order: (lat, lon)
    coordinates: list[tuple[float, float]]
    distance_miles: float
    duration_seconds: float
    via_summary: str = ""
    # Optional cumulative distance/duration pairs for multi-leg precision
    leg_progress: Optional[list[tuple[float, float]]] = None


@dataclass
class RouteSummary:
    miles_by_risk: dict[str, float]
    avg_risk_score: float
    max_risk: RiskLevel
    max_wind_mph: float
    max_gust_mph: float
    max_rain_in_hr: float
    max_snow_in_hr: float
    load_escalations_count: int
    recommendation_reason: str = ""


@dataclass
class EvaluatedRoute:
    id: str
    label: str
    source: str
    geometry_coords: list[list[float]]  # GeoJSON [lon, lat]
    distance_miles: float
    duration_seconds: float
    eta_arrival_time: datetime
    checkpoints: list[Checkpoint]
    segments: list[RouteSegment]
    summary: RouteSummary
    rank: int = 1
    is_recommended: bool = False
    via_summary: str = ""


@dataclass
class HeatmapGrid:
    # [min_lon, min_lat, max_lon, max_lat]
    bbox: list[float]
    rows: int
    cols: int
    points: list[LatLon]
    corridor_weights: list[float]
    timestamps: list[str] = field(default_factory=list)
    wind_mph: list[list[float]] = field(default_factory=list)
    rain_in_hr: list[list[float]] = field(default_factory=list)
    snow_in_hr: list[list[float]] = field(default_factory=list)
    hourly_corridor_peak_risk: list[int] = field(default_factory=list)
