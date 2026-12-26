from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, Sequence

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from routing.domain.models import GeocodeResult, LatLon, RawRoute, WeatherSample


class UpstreamServiceError(Exception):
    """Normalized error raised by routing, geocoding, or weather providers."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "upstream_error",
        status_code: int = 502,
        provider: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.provider = provider


def build_http_session(user_agent: str = "WeatherAwareTruckRouter/1.0") -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=0.35,
        status_forcelist=(502, 503, 504),
        allowed_methods=("GET", "POST"),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": user_agent})
    return session


@dataclass
class PointHourlySeries:
    times_epoch: list[float]
    wind_mph: list[float]
    gust_mph: list[float]
    wind_dir_deg: list[float]
    rain_in_hr: list[float]
    snow_in_hr: list[float]
    temp_f: list[float]


class RoutingProvider(Protocol):
    name: str

    def get_routes(
        self, origin: LatLon, destination: LatLon, target_count: int = 3
    ) -> tuple[list[RawRoute], bool]:
        """Return (up to target_count distinct routes, fallback_routes_used)."""
        ...


class GeocodingProvider(Protocol):
    name: str

    def search(self, query: str, limit: int = 6) -> list[GeocodeResult]:
        ...


class WeatherProvider(Protocol):
    name: str

    def fetch_hourly_series(
        self,
        points: Sequence[LatLon],
        start_dt: datetime,
        end_dt: datetime,
    ) -> list[PointHourlySeries]:
        ...

    def sample_at_eta(self, series: PointHourlySeries, eta: datetime) -> WeatherSample:
        ...
