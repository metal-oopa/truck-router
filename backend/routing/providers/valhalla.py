from __future__ import annotations

import logging
import re
from collections import defaultdict
from typing import Any

import requests

from routing.domain.geometry import compute_route_overlap, decode_polyline, offset_waypoint
from routing.domain.models import LatLon, RawRoute

from .base import UpstreamServiceError, build_http_session

logger = logging.getLogger(__name__)

INTERSTATE_RE = re.compile(r"^I[\s-]?(\d+[A-Z]?)$", re.IGNORECASE)
HIGHWAY_RE = re.compile(r"^(US[\s-]?\d+[A-Z]?|[A-Z]{2}-\d+|SR-\d+|Route \d+)$", re.IGNORECASE)

DETOUR_CANDIDATES: list[tuple[float, float]] = [
    (0.5, 0.22),
    (0.5, -0.22),
    (0.5, 0.36),
    (0.5, -0.36),
]


def _normalize_highway_name(name: str) -> str:
    m = INTERSTATE_RE.match(name)
    if m:
        return f"I-{m.group(1).upper()}"
    return name


def _extract_primary_road(maneuvers: list[dict[str, Any]]) -> str:
    """Pick the major interstate/highway name covering the longest share of a Valhalla trip."""
    length_by_name: dict[str, float] = defaultdict(float)
    interstate_by_name: dict[str, float] = defaultdict(float)
    highway_by_name: dict[str, float] = defaultdict(float)

    for m in maneuvers:
        length = float(m.get("length", 0.0) or 0.0)
        names = m.get("street_names") or []
        if not names or length <= 0:
            continue
        for raw_name in names:
            name = str(raw_name).strip()
            if not name:
                continue
            if INTERSTATE_RE.match(name):
                interstate_by_name[_normalize_highway_name(name)] += length
            elif HIGHWAY_RE.match(name):
                highway_by_name[name] += length
        first = str(names[0]).strip()
        if first:
            length_by_name[first] += length

    if interstate_by_name:
        return max(interstate_by_name.items(), key=lambda item: item[1])[0]
    if highway_by_name:
        return max(highway_by_name.items(), key=lambda item: item[1])[0]
    if length_by_name:
        return max(length_by_name.items(), key=lambda item: item[1])[0]
    return ""


class ValhallaRoutingProvider:
    name = "valhalla"

    def __init__(self, base_url: str = "https://valhalla1.openstreetmap.de") -> None:
        self.base_url = base_url.rstrip("/")
        self.session = build_http_session()

    def _call_route(
        self, locations: list[dict[str, Any]], alternates: int = 0
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "locations": locations,
            "costing": "truck",
            "units": "miles",
            "directions_options": {"units": "miles"},
            "alternates": alternates,
        }
        try:
            resp = self.session.post(
                f"{self.base_url}/route",
                json=payload,
                timeout=(4, 14),
            )
        except requests.Timeout as exc:
            raise UpstreamServiceError(
                "Routing service timed out. Try again shortly.",
                code="timeout",
                status_code=504,
                provider=self.name,
            ) from exc
        except requests.RequestException as exc:
            raise UpstreamServiceError(
                f"Routing service unreachable: {exc}",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            ) from exc

        if resp.status_code == 429:
            raise UpstreamServiceError(
                "Routing service is rate-limited. Wait a moment and retry.",
                code="rate_limited",
                status_code=429,
                provider=self.name,
            )
        if resp.status_code >= 400:
            detail = ""
            try:
                detail = resp.json().get("error", "")
            except ValueError:
                detail = resp.text[:160]
            raise UpstreamServiceError(
                f"No drivable truck route found ({detail or resp.status_code}).",
                code="no_routes_found" if resp.status_code == 400 else "upstream_error",
                status_code=400 if resp.status_code == 400 else 502,
                provider=self.name,
            )

        try:
            return resp.json()
        except ValueError as exc:
            raise UpstreamServiceError(
                "Routing service returned invalid JSON.",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            ) from exc

    def _parse_trip(self, trip: dict[str, Any], idx: int, source: str) -> RawRoute | None:
        legs = trip.get("legs") or []
        if not legs:
            return None
        coords: list[tuple[float, float]] = []
        maneuvers: list[dict[str, Any]] = []
        for leg in legs:
            shape = leg.get("shape")
            if shape:
                leg_coords = decode_polyline(shape, precision=6)
                if coords and leg_coords and coords[-1] == leg_coords[0]:
                    coords.extend(leg_coords[1:])
                else:
                    coords.extend(leg_coords)
            maneuvers.extend(leg.get("maneuvers") or [])

        if len(coords) < 2:
            return None
        summary = trip.get("summary") or {}
        dist_miles = float(summary.get("length", 0.0) or 0.0)
        dur_seconds = float(summary.get("time", 0.0) or 0.0)
        if dist_miles <= 0 or dur_seconds <= 0:
            return None

        via = _extract_primary_road(maneuvers)
        label = f"Route {idx}" + (f" · {via}" if via else "")
        return RawRoute(
            id=f"route-{idx}",
            label=label,
            source=source,
            coordinates=coords,
            distance_miles=dist_miles,
            duration_seconds=dur_seconds,
            via_summary=via,
        )

    def _is_distinct(
        self, candidate: RawRoute, existing: list[RawRoute], threshold: float = 0.82
    ) -> bool:
        return all(
            compute_route_overlap(candidate.coordinates, r.coordinates) < threshold
            for r in existing
        )

    def get_routes(
        self, origin: LatLon, destination: LatLon, target_count: int = 3
    ) -> tuple[list[RawRoute], bool]:
        locs = [
            {"lat": origin.lat, "lon": origin.lon, "type": "break"},
            {"lat": destination.lat, "lon": destination.lon, "type": "break"},
        ]
        data = self._call_route(locs, alternates=max(0, target_count - 1))

        accepted: list[RawRoute] = []
        primary_trip = data.get("trip")
        if primary_trip:
            parsed = self._parse_trip(primary_trip, 1, "native_primary")
            if parsed:
                accepted.append(parsed)

        for alt in data.get("alternates") or []:
            if len(accepted) >= target_count:
                break
            alt_trip = alt.get("trip") if isinstance(alt, dict) else None
            if not alt_trip:
                continue
            parsed = self._parse_trip(alt_trip, len(accepted) + 1, "native_alternative")
            if parsed and self._is_distinct(parsed, accepted):
                accepted.append(parsed)

        if not accepted:
            raise UpstreamServiceError(
                "No drivable truck route found between those locations.",
                code="no_routes_found",
                status_code=404,
                provider=self.name,
            )

        fallback_used = False
        # Supplement with perpendicular waypoint detours if engine gave fewer than target_count
        if len(accepted) < target_count:
            for frac, lateral in DETOUR_CANDIDATES:
                if len(accepted) >= target_count:
                    break
                wp = offset_waypoint(origin, destination, fraction_along=frac, lateral_fraction=lateral)
                detour_locs = [
                    {"lat": origin.lat, "lon": origin.lon, "type": "break"},
                    {"lat": wp.lat, "lon": wp.lon, "type": "through"},
                    {"lat": destination.lat, "lon": destination.lon, "type": "break"},
                ]
                try:
                    detour_data = self._call_route(detour_locs, alternates=0)
                    detour_trip = detour_data.get("trip")
                    if not detour_trip:
                        continue
                    parsed = self._parse_trip(
                        detour_trip, len(accepted) + 1, "waypoint_detour"
                    )
                    if parsed and self._is_distinct(parsed, accepted, threshold=0.80):
                        # Ignore absurdly huge detours (> 2.1x primary route)
                        if parsed.distance_miles <= accepted[0].distance_miles * 2.1:
                            accepted.append(parsed)
                            fallback_used = True
                except UpstreamServiceError as exc:
                    logger.warning("Detour candidate (%s, %s) failed: %s", frac, lateral, exc.message)
                    # Public Valhalla caps total path distance (~1,500 km); don't repeat doomed calls
                    if "max distance limit" in exc.message.lower():
                        break
                    continue

        # Ensure contiguous route IDs & labels
        for i, r in enumerate(accepted, start=1):
            r.id = f"route-{i}"
            r.label = f"Route {i}" + (f" · {r.via_summary}" if r.via_summary else "")

        return accepted, fallback_used
