from __future__ import annotations

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from django.conf import settings
from django.core.cache import cache

from routing.domain.geometry import (
    build_risk_segments,
    compute_route_overlap,
    downsample_coords,
    sample_checkpoints,
)
from routing.domain.grid import build_corridor_grid
from routing.domain.models import (
    EvaluatedRoute,
    LatLon,
    RawRoute,
    WeatherSample,
)
from routing.domain.ranker import rank_routes, summarize_checkpoints
from routing.domain.risk import assess_risk
from routing.providers.base import (
    GeocodingProvider,
    PointHourlySeries,
    RoutingProvider,
    UpstreamServiceError,
    WeatherProvider,
)
from routing.providers.mapbox import MapboxRoutingProvider
from routing.providers.open_meteo import OpenMeteoWeatherProvider
from routing.providers.osrm import OsrmRoutingProvider
from routing.providers.photon import PhotonGeocodingProvider
from routing.providers.valhalla import ValhallaRoutingProvider

logger = logging.getLogger(__name__)

HEATMAP_HORIZON_HOURS = 48


def _make_cache_key(prefix: str, raw: str) -> str:
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"wtrouter:{prefix}:{digest}"


def build_default_routing_provider() -> RoutingProvider:
    choice = settings.ROUTING_PROVIDER
    if choice == "mapbox" and settings.MAPBOX_ACCESS_TOKEN:
        return MapboxRoutingProvider(access_token=settings.MAPBOX_ACCESS_TOKEN)
    if choice == "osrm":
        return OsrmRoutingProvider(base_url=settings.OSRM_BASE_URL)
    return ValhallaRoutingProvider(base_url=settings.VALHALLA_BASE_URL)


def build_default_geocoding_provider() -> GeocodingProvider:
    return PhotonGeocodingProvider(
        base_url=settings.PHOTON_BASE_URL,
        nominatim_url=settings.NOMINATIM_BASE_URL,
        user_agent=settings.NOMINATIM_USER_AGENT,
    )


def build_default_weather_provider() -> WeatherProvider:
    return OpenMeteoWeatherProvider(base_url=settings.OPEN_METEO_BASE_URL)


def _floor_to_hour_utc(dt: datetime) -> datetime:
    utc = dt.astimezone(timezone.utc)
    return utc.replace(minute=0, second=0, microsecond=0)


def _extract_heatmap_matrices(
    series_list: list[PointHourlySeries],
    weather_provider: WeatherProvider,
    base_hour_utc: datetime,
    load_weight_lbs: float,
    horizon_hours: int = HEATMAP_HORIZON_HOURS,
) -> tuple[list[str], list[list[float]], list[list[float]], list[list[float]], list[int]]:
    timestamps: list[str] = []
    hour_dts: list[datetime] = []
    for h in range(horizon_hours + 1):
        dt = base_hour_utc + timedelta(hours=h)
        hour_dts.append(dt)
        timestamps.append(dt.isoformat().replace("+00:00", "Z"))

    wind_mat: list[list[float]] = []
    rain_mat: list[list[float]] = []
    snow_mat: list[list[float]] = []
    peak_risks = [0] * (horizon_hours + 1)

    for series in series_list:
        w_row: list[float] = []
        r_row: list[float] = []
        s_row: list[float] = []
        for h, dt in enumerate(hour_dts):
            sample = weather_provider.sample_at_eta(series, dt)
            w_row.append(round(sample.wind_mph, 1))
            r_row.append(round(sample.rain_in_hr, 2))
            s_row.append(round(sample.snow_in_hr, 2))
            assessment = assess_risk(sample, load_weight_lbs)
            if assessment.score > peak_risks[h]:
                peak_risks[h] = assessment.score
        wind_mat.append(w_row)
        rain_mat.append(r_row)
        snow_mat.append(s_row)

    return timestamps, wind_mat, rain_mat, snow_mat, peak_risks


def _serialize_route(route: EvaluatedRoute) -> dict[str, Any]:
    return {
        "id": route.id,
        "rank": route.rank,
        "is_recommended": route.is_recommended,
        "label": route.label,
        "source": route.source,
        "via_summary": route.via_summary,
        "geometry": {
            "type": "LineString",
            "coordinates": route.geometry_coords,
        },
        "distance_miles": round(route.distance_miles, 1),
        "duration_seconds": int(round(route.duration_seconds)),
        "eta_arrival_time": route.eta_arrival_time.astimezone(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "summary": {
            "miles_by_risk": route.summary.miles_by_risk,
            "avg_risk_score": route.summary.avg_risk_score,
            "max_risk": route.summary.max_risk.value,
            "max_wind_mph": route.summary.max_wind_mph,
            "max_gust_mph": route.summary.max_gust_mph,
            "max_rain_in_hr": route.summary.max_rain_in_hr,
            "max_snow_in_hr": route.summary.max_snow_in_hr,
            "load_escalations_count": route.summary.load_escalations_count,
            "recommendation_reason": route.summary.recommendation_reason,
        },
        "segments": [
            {
                "start_mile": seg.start_mile,
                "end_mile": seg.end_mile,
                "risk": seg.risk.value,
                "coordinates": seg.coordinates,
            }
            for seg in route.segments
        ],
        "checkpoints": [
            {
                "index": cp.index,
                "milepost": cp.milepost,
                "segment_miles": round(cp.segment_miles, 1),
                "lat": round(cp.lat, 5),
                "lon": round(cp.lon, 5),
                "eta": cp.eta.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                "hours_from_departure": cp.hours_from_departure,
                "weather": {
                    "wind_mph": cp.weather.wind_mph,
                    "gust_mph": cp.weather.gust_mph,
                    "wind_dir_deg": cp.weather.wind_dir_deg,
                    "rain_in_hr": cp.weather.rain_in_hr,
                    "snow_in_hr": cp.weather.snow_in_hr,
                    "temp_f": cp.weather.temp_f,
                }
                if cp.weather
                else None,
                "risk": {
                    "level": cp.risk.level.value,
                    "score": cp.risk.score,
                    "wind_level": cp.risk.wind_level.value,
                    "wind_base_level": cp.risk.wind_base_level.value,
                    "rain_level": cp.risk.rain_level.value,
                    "snow_level": cp.risk.snow_level.value,
                    "load_override_reason": cp.risk.load_override_reason,
                    "dominant_hazard": cp.risk.dominant_hazard,
                }
                if cp.risk
                else None,
            }
            for cp in route.checkpoints
        ],
    }


def _fetch_routes_with_fallback(
    origin: LatLon,
    destination: LatLon,
    routing_provider: RoutingProvider,
    fallback_provider: RoutingProvider | None,
) -> tuple[list[RawRoute], bool, str]:
    route_key = _make_cache_key(
        "routes",
        f"{routing_provider.name}:{origin.lat:.4f},{origin.lon:.4f}:{destination.lat:.4f},{destination.lon:.4f}",
    )
    cached = cache.get(route_key)
    if cached is not None:
        return cached

    try:
        raw_routes, fallback_used = routing_provider.get_routes(origin, destination, target_count=3)
        active_name = routing_provider.name
        # Supplement with fallback provider if primary hit distance limits / returned < 3 routes
        if len(raw_routes) < 3 and fallback_provider is not None:
            try:
                extra_routes, _ = fallback_provider.get_routes(
                    origin, destination, target_count=3
                )
                for cand in extra_routes:
                    if len(raw_routes) >= 3:
                        break
                    if cand.distance_miles > raw_routes[0].distance_miles * 2.1:
                        continue
                    is_distinct = all(
                        compute_route_overlap(cand.coordinates, ex.coordinates) < 0.80
                        for ex in raw_routes
                    )
                    if is_distinct:
                        cand.source = "waypoint_detour"
                        raw_routes.append(cand)
                        fallback_used = True
                # Re-number cleanly after merging supplemental routes
                for i, r in enumerate(raw_routes, start=1):
                    r.id = f"route-{i}"
                    r.label = f"Route {i}" + (f" · {r.via_summary}" if r.via_summary else "")
            except UpstreamServiceError as exc:
                logger.warning("Supplemental routing fallback failed: %s", exc.message)

        result = (raw_routes, fallback_used, active_name)
        cache.set(route_key, result, settings.CACHE_ROUTE_TTL)
        return result
    except UpstreamServiceError as exc:
        if fallback_provider is None or exc.code == "no_routes_found":
            raise
        logger.warning(
            "Primary routing provider '%s' failed (%s); falling back to '%s'",
            routing_provider.name,
            exc.message,
            fallback_provider.name,
        )
        raw_routes, fallback_used = fallback_provider.get_routes(origin, destination, target_count=3)
        result = (raw_routes, True, fallback_provider.name)
        cache.set(route_key, result, settings.CACHE_ROUTE_TTL)
        return result


def analyze_trip(
    *,
    origin: LatLon,
    destination: LatLon,
    departure_time: datetime,
    load_weight_lbs: float,
    spacing_miles: int,
    routing_provider: RoutingProvider | None = None,
    weather_provider: WeatherProvider | None = None,
    fallback_routing_provider: RoutingProvider | None = None,
) -> dict[str, Any]:
    dep_utc = departure_time.astimezone(timezone.utc)
    rp = routing_provider or build_default_routing_provider()
    wp = weather_provider or build_default_weather_provider()
    if fallback_routing_provider is None and rp.name != "osrm" and routing_provider is None:
        fallback_routing_provider = OsrmRoutingProvider(base_url=settings.OSRM_BASE_URL)

    raw_routes, fallback_used, active_routing_name = _fetch_routes_with_fallback(
        origin, destination, rp, fallback_routing_provider
    )

    # Step 1: Sample checkpoints for every route using truck ETA
    sampled_routes = []
    all_cp_points: list[LatLon] = []
    cp_offsets: list[tuple[int, int]] = []
    max_eta = dep_utc

    for r in raw_routes:
        cps, coords, cum_dists = sample_checkpoints(
            r.coordinates,
            r.distance_miles,
            r.duration_seconds,
            dep_utc,
            float(spacing_miles),
        )
        start_idx = len(all_cp_points)
        all_cp_points.extend(LatLon(lat=cp.lat, lon=cp.lon) for cp in cps)
        cp_offsets.append((start_idx, len(cps)))
        if cps and cps[-1].eta > max_eta:
            max_eta = cps[-1].eta
        sampled_routes.append((r, cps, coords, cum_dists))

    # Step 2: Build 48h corridor heatmap grid
    grid = build_corridor_grid([r.coordinates for r in raw_routes], max_points=96)
    base_hour_utc = _floor_to_hour_utc(dep_utc)
    grid_end_utc = base_hour_utc + timedelta(hours=HEATMAP_HORIZON_HOURS)

    # Step 3: Fetch checkpoint weather + grid weather concurrently (with weather cache)
    weather_cp_key = _make_cache_key(
        "wx_cp",
        f"{dep_utc.strftime('%Y%m%d%H')}:{max_eta.strftime('%Y%m%d%H')}:"
        + "|".join(f"{p.lat:.2f},{p.lon:.2f}" for p in all_cp_points),
    )
    weather_grid_key = _make_cache_key(
        "wx_grid",
        f"{grid.bbox}:{grid.rows}x{grid.cols}:{base_hour_utc.strftime('%Y%m%d%H')}",
    )

    def _get_cp_series() -> list[PointHourlySeries]:
        cached_cp = cache.get(weather_cp_key)
        if cached_cp is not None and len(cached_cp) == len(all_cp_points):
            return cached_cp
        fetched = wp.fetch_hourly_series(all_cp_points, dep_utc, max_eta)
        cache.set(weather_cp_key, fetched, settings.CACHE_WEATHER_TTL)
        return fetched

    def _get_grid_series() -> list[PointHourlySeries]:
        cached_grid = cache.get(weather_grid_key)
        if cached_grid is not None and len(cached_grid) == len(grid.points):
            return cached_grid
        fetched = wp.fetch_hourly_series(grid.points, base_hour_utc, grid_end_utc)
        cache.set(weather_grid_key, fetched, settings.CACHE_WEATHER_TTL)
        return fetched

    with ThreadPoolExecutor(max_workers=2) as pool:
        cp_fut = pool.submit(_get_cp_series)
        grid_fut = pool.submit(_get_grid_series)
        cp_series = cp_fut.result()
        grid_series = grid_fut.result()

    # Step 4: Score every checkpoint, build risk segments, summarize & rank
    evaluated: list[EvaluatedRoute] = []
    for (raw, cps, coords, cum_dists), (start_idx, count) in zip(sampled_routes, cp_offsets):
        for local_idx, cp in enumerate(cps):
            sample: WeatherSample = wp.sample_at_eta(cp_series[start_idx + local_idx], cp.eta)
            cp.weather = sample
            cp.risk = assess_risk(sample, load_weight_lbs)

        segments = build_risk_segments(cps, coords, cum_dists)
        summary = summarize_checkpoints(cps)
        compact_coords = [
            [round(lon, 5), round(lat, 5)]
            for lat, lon in downsample_coords(coords, max_points=260)
        ]
        eta_arrival = cps[-1].eta if cps else dep_utc + timedelta(seconds=raw.duration_seconds)

        evaluated.append(
            EvaluatedRoute(
                id=raw.id,
                label=raw.label,
                source=raw.source,
                via_summary=raw.via_summary,
                geometry_coords=compact_coords,
                distance_miles=raw.distance_miles,
                duration_seconds=raw.duration_seconds,
                eta_arrival_time=eta_arrival,
                checkpoints=cps,
                segments=segments,
                summary=summary,
            )
        )

    ranked, all_no_travel = rank_routes(evaluated)

    # Step 5: Assemble 48h heatmap matrices & peak corridor risk sparkline
    timestamps, wind_mat, rain_mat, snow_mat, _ = _extract_heatmap_matrices(
        grid_series,
        wp,
        base_hour_utc,
        load_weight_lbs,
        horizon_hours=HEATMAP_HORIZON_HOURS,
    )

    # Mask peak sparkline to cells near the route corridor (weight > 0.25)
    corridor_peak_risks = [0] * (HEATMAP_HORIZON_HOURS + 1)
    active_indices = [i for i, w in enumerate(grid.corridor_weights) if w >= 0.25]
    if not active_indices:
        active_indices = list(range(len(grid.points)))
    for h in range(HEATMAP_HORIZON_HOURS + 1):
        best = 0
        for idx in active_indices:
            sample = WeatherSample(
                wind_mph=wind_mat[idx][h],
                gust_mph=wind_mat[idx][h],
                wind_dir_deg=0.0,
                rain_in_hr=rain_mat[idx][h],
                snow_in_hr=snow_mat[idx][h],
                temp_f=32.0,
            )
            score = assess_risk(sample, load_weight_lbs).score
            if score > best:
                best = score
        corridor_peak_risks[h] = best

    return {
        "request_meta": {
            "spacing_miles": spacing_miles,
            "load_weight_lbs": round(load_weight_lbs, 0),
            "departure_time": dep_utc.isoformat().replace("+00:00", "Z"),
            "routing_provider": active_routing_name,
            "weather_provider": wp.name,
            "fallback_routes_used": fallback_used,
            "all_routes_no_travel": all_no_travel,
            "route_count": len(ranked),
            "horizon_hours": HEATMAP_HORIZON_HOURS,
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
        "recommended_route_id": ranked[0].id if ranked else None,
        "routes": [_serialize_route(r) for r in ranked],
        "heatmap": {
            "bbox": grid.bbox,
            "rows": grid.rows,
            "cols": grid.cols,
            "timestamps": timestamps,
            "corridor_weights": grid.corridor_weights,
            "points": [
                {"lat": p.lat, "lon": p.lon} for p in grid.points
            ],
            "wind_mph": wind_mat,
            "rain_in_hr": rain_mat,
            "snow_in_hr": snow_mat,
            "hourly_corridor_peak_risk": corridor_peak_risks,
        },
    }
