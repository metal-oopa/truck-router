from datetime import datetime, timezone

import pytest

from routing.domain.geometry import (
    build_risk_segments,
    compute_mileposts,
    compute_route_overlap,
    decode_polyline,
    haversine_miles,
    offset_waypoint,
    sample_checkpoints,
)
from routing.domain.models import LatLon, RiskAssessment, RiskLevel


def _encode_polyline(coords: list[tuple[float, float]], precision: int = 6) -> str:
    factor = 10 ** precision
    out = []
    prev_lat = 0
    prev_lon = 0
    for lat, lon in coords:
        ilat = int(round(lat * factor))
        ilon = int(round(lon * factor))
        for val in (ilat - prev_lat, ilon - prev_lon):
            v = ~(val << 1) if val < 0 else (val << 1)
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def test_decode_polyline6_roundtrip():
    original = [(41.878113, -87.629799), (41.525031, -90.577637), (39.739236, -104.990251)]
    encoded = _encode_polyline(original, precision=6)
    decoded = decode_polyline(encoded, precision=6)
    assert len(decoded) == len(original)
    for (lat1, lon1), (lat2, lon2) in zip(original, decoded):
        assert lat1 == pytest.approx(lat2, abs=1e-6)
        assert lon1 == pytest.approx(lon2, abs=1e-6)


@pytest.mark.parametrize("spacing", [10, 25, 50])
def test_sample_checkpoints_voronoi_sums_to_total_distance(spacing):
    coords = [(41.0, -88.0), (41.0, -90.0), (41.0, -92.0)]
    total_dist = 208.7
    total_dur = 12600.0
    dep = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)

    checkpoints, _, _ = sample_checkpoints(coords, total_dist, total_dur, dep, spacing)
    assert checkpoints[0].milepost == 0.0
    assert checkpoints[-1].milepost == pytest.approx(total_dist, abs=0.01)
    assert sum(cp.segment_miles for cp in checkpoints) == pytest.approx(total_dist, abs=0.01)
    # ETAs strictly increase
    for a, b in zip(checkpoints, checkpoints[1:]):
        assert b.eta > a.eta
    assert checkpoints[-1].eta == dep.replace(hour=11, minute=30)


def test_compute_mileposts_short_route():
    posts = compute_mileposts(12.3, 25)
    assert posts == [0.0, 12.3]


def test_build_risk_segments_merges_adjacent_equal_risks():
    coords = [(40.0, -90.0), (40.0, -91.0), (40.0, -92.0), (40.0, -93.0)]
    dep = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)
    checkpoints, out_coords, cum_dists = sample_checkpoints(coords, 150.0, 9000.0, dep, 50)
    levels = [RiskLevel.LOW, RiskLevel.LOW, RiskLevel.HIGH, RiskLevel.HIGH]
    for cp, lvl in zip(checkpoints, levels):
        cp.risk = RiskAssessment(
            level=lvl,
            score=lvl.score,
            wind_level=lvl,
            wind_base_level=lvl,
            rain_level=RiskLevel.LOW,
            snow_level=RiskLevel.LOW,
            load_override_reason=None,
            dominant_hazard="wind",
        )
    segs = build_risk_segments(checkpoints, out_coords, cum_dists)
    assert len(segs) == 2
    assert segs[0].risk == RiskLevel.LOW
    assert segs[1].risk == RiskLevel.HIGH
    # Segments join seamlessly
    assert segs[0].coordinates[-1] == segs[1].coordinates[0]


def test_route_overlap_identifies_duplicate_vs_distinct():
    route_a = [(41.8, -87.6), (41.6, -90.5), (41.2, -95.9), (39.7, -104.9)]
    route_dup = [(41.81, -87.6), (41.59, -90.51), (41.21, -95.91), (39.71, -104.9)]
    route_alt = [(41.8, -87.6), (39.8, -89.6), (39.1, -94.5), (39.7, -104.9)]
    assert compute_route_overlap(route_a, route_dup) > 0.9
    assert compute_route_overlap(route_a, route_alt) < 0.75


def test_offset_waypoint_is_perpendicular():
    origin = LatLon(40.0, -90.0)
    dest = LatLon(40.0, -86.0)
    wp_north = offset_waypoint(origin, dest, fraction_along=0.5, lateral_fraction=0.25)
    wp_south = offset_waypoint(origin, dest, fraction_along=0.5, lateral_fraction=-0.25)
    assert wp_north.lat > 40.0
    assert wp_south.lat < 40.0
    assert haversine_miles((wp_north.lat, wp_north.lon), (40.0, -88.0)) == pytest.approx(
        haversine_miles((wp_south.lat, wp_south.lon), (40.0, -88.0)), rel=0.02
    )
