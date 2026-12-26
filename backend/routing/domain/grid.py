from __future__ import annotations

import math
from typing import Sequence

from .geometry import downsample_coords, haversine_miles
from .models import HeatmapGrid, LatLon


def build_corridor_grid(
    route_coords_list: Sequence[Sequence[tuple[float, float]]],
    max_points: int = 96,
) -> HeatmapGrid:
    """Build an aspect-ratio-balanced lat/lon grid covering all route corridors.

    Every grid cell also carries a soft corridor_weight in [0.0, 1.0] so the client
    can feather the weather heatmap cleanly around the actual route corridors.
    """
    all_pts = [pt for coords in route_coords_list for pt in coords]
    if not all_pts:
        raise ValueError("Cannot build heatmap grid without route coordinates")

    lats = [p[0] for p in all_pts]
    lons = [p[1] for p in all_pts]
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)

    mid_lat = 0.5 * (min_lat + max_lat)
    cos_lat = max(0.15, math.cos(math.radians(mid_lat)))

    lat_span_miles = max(1.0, (max_lat - min_lat) * 69.0)
    lon_span_miles = max(1.0, (max_lon - min_lon) * 69.0 * cos_lat)
    max_span_miles = max(lat_span_miles, lon_span_miles)

    pad_miles = max(35.0, max_span_miles * 0.16)
    pad_lat = pad_miles / 69.0
    pad_lon = pad_miles / (69.0 * cos_lat)

    bbox_min_lat = max(-85.0, min_lat - pad_lat)
    bbox_max_lat = min(85.0, max_lat + pad_lat)
    bbox_min_lon = max(-180.0, min_lon - pad_lon)
    bbox_max_lon = min(180.0, max_lon + pad_lon)

    width_miles = max(1.0, (bbox_max_lon - bbox_min_lon) * 69.0 * cos_lat)
    height_miles = max(1.0, (bbox_max_lat - bbox_min_lat) * 69.0)
    aspect = width_miles / height_miles

    # Target ~max_points grid nodes matched to corridor aspect ratio
    rows = max(6, min(12, int(round(math.sqrt(max_points / max(0.25, aspect))))))
    cols = max(6, min(16, int(round(max_points / rows))))
    while rows * cols > max_points:
        if cols >= rows and cols > 6:
            cols -= 1
        elif rows > 6:
            rows -= 1
        else:
            break

    # Pre-sample route corridors for fast corridor proximity weighting
    corridor_samples: list[tuple[float, float]] = []
    for coords in route_coords_list:
        corridor_samples.extend(downsample_coords(coords, max_points=45))

    inner_band = max(35.0, max_span_miles * 0.14)
    outer_band = max(75.0, max_span_miles * 0.34)

    points: list[LatLon] = []
    corridor_weights: list[float] = []
    for r in range(rows):
        lat_frac = r / (rows - 1) if rows > 1 else 0.5
        # Row 0 = north (max_lat) so row-major order matches canvas top-to-bottom pixels!
        lat = bbox_max_lat - lat_frac * (bbox_max_lat - bbox_min_lat)
        for c in range(cols):
            lon_frac = c / (cols - 1) if cols > 1 else 0.5
            lon = bbox_min_lon + lon_frac * (bbox_max_lon - bbox_min_lon)
            pt = (lat, lon)
            points.append(LatLon(lat=round(lat, 3), lon=round(lon, 3)))

            min_d = min(haversine_miles(pt, s) for s in corridor_samples)
            if min_d <= inner_band:
                weight = 1.0
            elif min_d >= outer_band:
                weight = 0.0
            else:
                t = (min_d - inner_band) / (outer_band - inner_band)
                # Smoothstep feathering
                weight = 1.0 - (t * t * (3.0 - 2.0 * t))
            corridor_weights.append(round(weight, 3))

    return HeatmapGrid(
        bbox=[
            round(bbox_min_lon, 4),
            round(bbox_min_lat, 4),
            round(bbox_max_lon, 4),
            round(bbox_max_lat, 4),
        ],
        rows=rows,
        cols=cols,
        points=points,
        corridor_weights=corridor_weights,
    )
