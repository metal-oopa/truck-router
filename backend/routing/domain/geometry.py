from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Sequence

from .models import Checkpoint, LatLon, RiskLevel, RouteSegment

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance between two (lat, lon) points in statute miles."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    sin_dlat = math.sin(dlat / 2.0)
    sin_dlon = math.sin(dlon / 2.0)
    h = sin_dlat * sin_dlat + math.cos(lat1) * math.cos(lat2) * sin_dlon * sin_dlon
    h = min(1.0, max(0.0, h))
    return 2.0 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def decode_polyline(encoded: str, precision: int = 6) -> list[tuple[float, float]]:
    """Decode an encoded polyline string into a list of (lat, lon) tuples.

    Valhalla uses precision=6; OSRM/Google/Mapbox encoded polylines use precision=5.
    """
    if not encoded:
        return []
    factor = 10 ** precision
    coords: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lon = 0
    length = len(encoded)

    while index < length:
        shift = 0
        result = 0
        while True:
            if index >= length:
                raise ValueError("Truncated polyline latitude encoding")
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if (result & 1) else (result >> 1)
        lat += dlat

        shift = 0
        result = 0
        while True:
            if index >= length:
                raise ValueError("Truncated polyline longitude encoding")
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlon = ~(result >> 1) if (result & 1) else (result >> 1)
        lon += dlon

        coords.append((lat / factor, lon / factor))

    return coords


def cumulative_distances_miles(coords: Sequence[tuple[float, float]]) -> list[float]:
    if not coords:
        return []
    dists = [0.0]
    total = 0.0
    for i in range(1, len(coords)):
        total += haversine_miles(coords[i - 1], coords[i])
        dists.append(total)
    return dists


def _scaled_cumulative_distances(
    coords: Sequence[tuple[float, float]], target_total_miles: float
) -> list[float]:
    raw = cumulative_distances_miles(coords)
    if not raw:
        return []
    raw_total = raw[-1]
    if raw_total <= 1e-9 or target_total_miles <= 0:
        return raw
    scale = target_total_miles / raw_total
    return [d * scale for d in raw]


def _interp_coord(
    coords: Sequence[tuple[float, float]],
    cum_dists: Sequence[float],
    target_mile: float,
) -> tuple[float, float]:
    if not coords:
        raise ValueError("Cannot interpolate empty coordinate list")
    if len(coords) == 1 or target_mile <= cum_dists[0]:
        return coords[0]
    if target_mile >= cum_dists[-1]:
        return coords[-1]

    # Binary search for segment [lo, lo + 1]
    lo, hi = 0, len(cum_dists) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if cum_dists[mid] <= target_mile:
            lo = mid
        else:
            hi = mid

    d0, d1 = cum_dists[lo], cum_dists[hi]
    span = d1 - d0
    if span <= 1e-12:
        return coords[lo]
    t = (target_mile - d0) / span
    lat = coords[lo][0] + (coords[hi][0] - coords[lo][0]) * t
    lon = coords[lo][1] + (coords[hi][1] - coords[lo][1]) * t
    return (lat, lon)


def slice_polyline_geojson(
    coords: Sequence[tuple[float, float]],
    cum_dists: Sequence[float],
    start_mile: float,
    end_mile: float,
    max_points: int = 80,
) -> list[list[float]]:
    """Slice a (lat, lon) polyline between [start_mile, end_mile] into GeoJSON [lon, lat] coords."""
    if not coords:
        return []
    start_pt = _interp_coord(coords, cum_dists, start_mile)
    end_pt = _interp_coord(coords, cum_dists, end_mile)

    interior: list[tuple[float, float]] = []
    for pt, d in zip(coords, cum_dists):
        if start_mile < d < end_mile:
            interior.append(pt)

    full = [start_pt, *interior, end_pt]
    simplified = downsample_coords(full, max_points=max_points)
    return [[round(lon, 5), round(lat, 5)] for lat, lon in simplified]


def downsample_coords(
    coords: Sequence[tuple[float, float]], max_points: int = 500
) -> list[tuple[float, float]]:
    """Evenly stride-downsample coordinates while preserving exact start and end points."""
    n = len(coords)
    if n <= max_points or max_points < 2:
        return list(coords)
    result = [coords[0]]
    step = (n - 1) / (max_points - 1)
    for i in range(1, max_points - 1):
        result.append(coords[int(round(i * step))])
    result.append(coords[-1])
    return result


def compute_mileposts(total_distance_miles: float, spacing_miles: float) -> list[float]:
    """Generate mileposts at 0, s, 2s, ..., total_distance_miles."""
    if spacing_miles <= 0:
        raise ValueError("spacing_miles must be positive")
    total = max(0.0, float(total_distance_miles))
    if total <= 0.05:
        return [0.0]

    posts: list[float] = []
    m = 0.0
    # Avoid a tiny trailing duplicate near destination
    while m < total - 0.5:
        posts.append(round(m, 4))
        m += spacing_miles
    posts.append(round(total, 4))
    return posts


def sample_checkpoints(
    coords: Sequence[tuple[float, float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_time: datetime,
    spacing_miles: float,
) -> tuple[list[Checkpoint], list[tuple[float, float]], list[float]]:
    """Sample weather checkpoints along a route polyline with Voronoi segment attribution.

    Returns (checkpoints, coords, scaled_cum_dists) so segment slicing reuses distances.
    """
    if len(coords) == 0:
        raise ValueError("Route has no coordinates")

    cum_dists = _scaled_cumulative_distances(coords, total_distance_miles)
    effective_total = cum_dists[-1] if cum_dists else total_distance_miles
    mileposts = compute_mileposts(effective_total, spacing_miles)
    n = len(mileposts)

    # Compute Voronoi boundaries so sum(segment_miles) == effective_total
    bounds = [0.0]
    for i in range(n - 1):
        bounds.append(0.5 * (mileposts[i] + mileposts[i + 1]))
    bounds.append(effective_total)

    checkpoints: list[Checkpoint] = []
    for idx, mile in enumerate(mileposts):
        lat, lon = _interp_coord(coords, cum_dists, mile)
        frac = (mile / effective_total) if effective_total > 1e-9 else 0.0
        elapsed_sec = total_duration_seconds * frac
        eta = departure_time + timedelta(seconds=elapsed_sec)
        seg_miles = max(0.0, bounds[idx + 1] - bounds[idx])
        checkpoints.append(
            Checkpoint(
                index=idx,
                milepost=round(mile, 2),
                segment_miles=seg_miles,
                lat=lat,
                lon=lon,
                eta=eta,
                hours_from_departure=round(elapsed_sec / 3600.0, 2),
            )
        )

    return checkpoints, list(coords), cum_dists


def build_risk_segments(
    checkpoints: Sequence[Checkpoint],
    coords: Sequence[tuple[float, float]],
    cum_dists: Sequence[float],
    max_total_points: int = 700,
) -> list[RouteSegment]:
    """Build consecutive GeoJSON risk-colored polyline segments matching Voronoi checkpoint bounds."""
    n = len(checkpoints)
    if n == 0 or not coords:
        return []
    effective_total = cum_dists[-1] if cum_dists else 0.0
    bounds = [0.0]
    for i in range(n - 1):
        bounds.append(0.5 * (checkpoints[i].milepost + checkpoints[i + 1].milepost))
    bounds.append(effective_total)

    per_seg_max = max(6, min(60, max_total_points // max(1, n)))
    raw_segments: list[RouteSegment] = []

    for i, cp in enumerate(checkpoints):
        start_m = bounds[i]
        end_m = bounds[i + 1]
        risk = cp.risk.level if cp.risk is not None else RiskLevel.LOW
        seg_coords = slice_polyline_geojson(
            coords, cum_dists, start_m, end_m, max_points=per_seg_max
        )
        if len(seg_coords) < 2:
            continue
        raw_segments.append(
            RouteSegment(
                start_mile=round(start_m, 2),
                end_mile=round(end_m, 2),
                risk=risk,
                coordinates=seg_coords,
            )
        )

    # Merge adjacent segments with identical risk level to reduce GeoJSON features on the map
    merged: list[RouteSegment] = []
    for seg in raw_segments:
        if merged and merged[-1].risk == seg.risk:
            prev = merged[-1]
            # Avoid duplicating the shared join vertex
            join = seg.coordinates[1:] if (
                prev.coordinates and seg.coordinates and prev.coordinates[-1] == seg.coordinates[0]
            ) else seg.coordinates
            prev.coordinates.extend(join)
            prev.end_mile = seg.end_mile
        else:
            merged.append(seg)

    return merged


def compute_route_overlap(
    coords_a: Sequence[tuple[float, float]],
    coords_b: Sequence[tuple[float, float]],
    num_samples: int = 60,
    threshold_miles: float | None = None,
) -> float:
    """Compute symmetric geometric overlap between two routes in [0.0, 1.0].

    Two routes are considered duplicates when overlap >= ~0.85.
    """
    if not coords_a or not coords_b:
        return 0.0
    pts_a = downsample_coords(coords_a, max_points=num_samples)
    pts_b = downsample_coords(coords_b, max_points=num_samples)

    if threshold_miles is None:
        dist_a = cumulative_distances_miles(coords_a)[-1]
        dist_b = cumulative_distances_miles(coords_b)[-1]
        avg_dist = 0.5 * (dist_a + dist_b)
        # Adaptive corridor tolerance: 2% of route length, clamped [0.5, 12] miles
        threshold_miles = max(0.5, min(12.0, avg_dist * 0.02))

    def _frac_close(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> float:
        matched = 0
        for p in src:
            if any(haversine_miles(p, q) <= threshold_miles for q in dst):
                matched += 1
        return matched / len(src)

    return 0.5 * (_frac_close(pts_a, pts_b) + _frac_close(pts_b, pts_a))


def offset_waypoint(
    origin: LatLon,
    destination: LatLon,
    fraction_along: float = 0.5,
    lateral_fraction: float = 0.2,
) -> LatLon:
    """Compute a perpendicular detour waypoint offset laterally from the origin-destination line."""
    mid_lat_rad = math.radians(0.5 * (origin.lat + destination.lat))
    cos_lat = max(0.1, math.cos(mid_lat_rad))

    # Local planar coordinates (miles)
    dx = (destination.lon - origin.lon) * cos_lat * 69.0
    dy = (destination.lat - origin.lat) * 69.0
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return LatLon(
            lat=max(-85.0, min(85.0, origin.lat + 0.1)),
            lon=origin.lon,
        )

    # Unit perpendicular vector (-dy, dx) / length
    px = -dy / length
    py = dx / length

    base_x = dx * fraction_along
    base_y = dy * fraction_along

    offset_miles = length * lateral_fraction
    wx = base_x + px * offset_miles
    wy = base_y + py * offset_miles

    lat = origin.lat + (wy / 69.0)
    lon = origin.lon + (wx / (69.0 * cos_lat))

    lat = max(-85.0, min(85.0, lat))
    lon = ((lon + 180.0) % 360.0) - 180.0
    return LatLon(lat=round(lat, 5), lon=round(lon, 5))
