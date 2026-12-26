from __future__ import annotations

import bisect
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

import requests

from routing.domain.models import LatLon, WeatherSample

from .base import PointHourlySeries, UpstreamServiceError, build_http_session

MAX_COORDS_PER_BATCH = 75
HOURLY_VARIABLES = (
    "wind_speed_10m,wind_gusts_10m,wind_direction_10m,"
    "rain,showers,snowfall,temperature_2m"
)


def _clean_float(val: Any) -> float:
    if val is None:
        return 0.0
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(f) or math.isinf(f):
        return 0.0
    return f


def _parse_iso_utc(ts: str) -> float:
    # Open-Meteo GMT timestamps look like "2026-12-27T08:00"
    if ts.endswith("Z"):
        dt = datetime.fromisoformat(ts[:-1]).replace(tzinfo=timezone.utc)
    else:
        dt = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _interp_angle_deg(a: float, b: float, t: float) -> float:
    diff = ((b - a + 180.0) % 360.0) - 180.0
    return (a + diff * t) % 360.0


def _build_series(hourly: dict[str, Any]) -> PointHourlySeries:
    raw_times = hourly.get("time") or []
    times_epoch = [_parse_iso_utc(t) for t in raw_times]
    n = len(times_epoch)

    def _col(key: str, clamp_non_neg: bool = False) -> list[float]:
        arr = hourly.get(key) or []
        out = [_clean_float(arr[i] if i < len(arr) else 0.0) for i in range(n)]
        if clamp_non_neg:
            out = [max(0.0, v) for v in out]
        return out

    rain = _col("rain", clamp_non_neg=True)
    showers = _col("showers", clamp_non_neg=True)
    combined_rain = [round(r + s, 4) for r, s in zip(rain, showers)]

    return PointHourlySeries(
        times_epoch=times_epoch,
        wind_mph=_col("wind_speed_10m", clamp_non_neg=True),
        gust_mph=_col("wind_gusts_10m", clamp_non_neg=True),
        wind_dir_deg=_col("wind_direction_10m"),
        rain_in_hr=combined_rain,
        snow_in_hr=_col("snowfall", clamp_non_neg=True),
        temp_f=_col("temperature_2m"),
    )


class OpenMeteoWeatherProvider:
    name = "open-meteo"

    def __init__(self, base_url: str = "https://api.open-meteo.com/v1/forecast") -> None:
        self.base_url = base_url.rstrip("/")
        self.session = build_http_session()

    def _fetch_batch(
        self,
        batch: Sequence[LatLon],
        start_date: str,
        end_date: str,
    ) -> list[PointHourlySeries]:
        params = {
            "latitude": ",".join(f"{p.lat:.3f}" for p in batch),
            "longitude": ",".join(f"{p.lon:.3f}" for p in batch),
            "hourly": HOURLY_VARIABLES,
            "wind_speed_unit": "mph",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_date": start_date,
            "end_date": end_date,
        }
        try:
            resp = self.session.get(self.base_url, params=params, timeout=(4, 14))
        except requests.Timeout as exc:
            raise UpstreamServiceError(
                "Weather forecast service timed out. Please retry.",
                code="timeout",
                status_code=504,
                provider=self.name,
            ) from exc
        except requests.RequestException as exc:
            raise UpstreamServiceError(
                f"Weather forecast service unreachable: {exc}",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            ) from exc

        if resp.status_code == 429:
            raise UpstreamServiceError(
                "Weather API rate limit reached. Wait a moment and retry.",
                code="rate_limited",
                status_code=429,
                provider=self.name,
            )
        if resp.status_code >= 400:
            detail = ""
            try:
                detail = resp.json().get("reason", "")
            except ValueError:
                detail = resp.text[:160]
            raise UpstreamServiceError(
                f"Weather forecast request failed ({detail or resp.status_code}).",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            )

        payload = resp.json()
        # Open-Meteo returns a single dict when 1 coordinate is requested, else a list
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(batch):
            raise UpstreamServiceError(
                "Weather service returned an unexpected coordinate count.",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            )
        return [_build_series(item.get("hourly") or {}) for item in items]

    def fetch_hourly_series(
        self,
        points: Sequence[LatLon],
        start_dt: datetime,
        end_dt: datetime,
    ) -> list[PointHourlySeries]:
        if not points:
            return []

        start_utc = start_dt.astimezone(timezone.utc) - timedelta(hours=1)
        end_utc = end_dt.astimezone(timezone.utc) + timedelta(hours=2)
        start_date = start_utc.strftime("%Y-%m-%d")
        end_date = end_utc.strftime("%Y-%m-%d")

        batches = [
            points[i : i + MAX_COORDS_PER_BATCH]
            for i in range(0, len(points), MAX_COORDS_PER_BATCH)
        ]
        if len(batches) == 1:
            return self._fetch_batch(batches[0], start_date, end_date)

        results: list[list[PointHourlySeries]] = [[] for _ in batches]
        with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
            futures = [
                (idx, pool.submit(self._fetch_batch, batch, start_date, end_date))
                for idx, batch in enumerate(batches)
            ]
            for idx, fut in futures:
                results[idx] = fut.result()

        flat: list[PointHourlySeries] = []
        for group in results:
            flat.extend(group)
        return flat

    def sample_at_eta(self, series: PointHourlySeries, eta: datetime) -> WeatherSample:
        times = series.times_epoch
        if not times:
            return WeatherSample(0.0, 0.0, 0.0, 0.0, 0.0, 32.0)

        target = eta.astimezone(timezone.utc).timestamp()
        if target <= times[0]:
            return WeatherSample(
                wind_mph=round(series.wind_mph[0], 1),
                gust_mph=round(series.gust_mph[0], 1),
                wind_dir_deg=round(series.wind_dir_deg[0], 0),
                rain_in_hr=round(series.rain_in_hr[0], 3),
                snow_in_hr=round(series.snow_in_hr[0], 3),
                temp_f=round(series.temp_f[0], 1),
            )
        if target >= times[-1]:
            return WeatherSample(
                wind_mph=round(series.wind_mph[-1], 1),
                gust_mph=round(series.gust_mph[-1], 1),
                wind_dir_deg=round(series.wind_dir_deg[-1], 0),
                rain_in_hr=round(series.rain_in_hr[-1], 3),
                snow_in_hr=round(series.snow_in_hr[-1], 3),
                temp_f=round(series.temp_f[-1], 1),
            )

        hi = bisect.bisect_left(times, target)
        lo = max(0, hi - 1)
        t0, t1 = times[lo], times[hi]
        frac = (target - t0) / (t1 - t0) if t1 > t0 else 0.0

        wind = series.wind_mph[lo] + (series.wind_mph[hi] - series.wind_mph[lo]) * frac
        gust = series.gust_mph[lo] + (series.gust_mph[hi] - series.gust_mph[lo]) * frac
        temp = series.temp_f[lo] + (series.temp_f[hi] - series.temp_f[lo]) * frac
        wdir = _interp_angle_deg(series.wind_dir_deg[lo], series.wind_dir_deg[hi], frac)

        # Open-Meteo hourly rain/snow at timestamp T represents accumulation over (T-1, T],
        # so the enclosing bucket is hi when target is between (t0, t1].
        bucket = hi if target > t0 else lo
        return WeatherSample(
            wind_mph=round(max(0.0, wind), 1),
            gust_mph=round(max(0.0, gust), 1),
            wind_dir_deg=round(wdir, 0),
            rain_in_hr=round(max(0.0, series.rain_in_hr[bucket]), 3),
            snow_in_hr=round(max(0.0, series.snow_in_hr[bucket]), 3),
            temp_f=round(temp, 1),
        )
