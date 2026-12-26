from __future__ import annotations

import logging
from typing import Any

import requests

from routing.domain.geometry import compute_route_overlap, offset_waypoint
from routing.domain.models import LatLon, RawRoute

from .base import UpstreamServiceError, build_http_session
from .osrm import METERS_PER_MILE, _extract_osrm_road
from .valhalla import DETOUR_CANDIDATES

logger = logging.getLogger(__name__)


class MapboxRoutingProvider:
    name = "mapbox"

    def __init__(self, access_token: str) -> None:
        self.access_token = access_token
        self.session = build_http_session()

    def _call(self, points: list[LatLon], alternatives: bool) -> dict[str, Any]:
        coord_str = ";".join(f"{p.lon:.5f},{p.lat:.5f}" for p in points)
        url = f"https://api.mapbox.com/directions/v5/mapbox/driving/{coord_str}"
        params = {
            "alternatives": "true" if alternatives else "false",
            "overview": "full",
            "geometries": "geojson",
            "steps": "true",
            "access_token": self.access_token,
        }
        try:
            resp = self.session.get(url, params=params, timeout=(4, 12))
        except requests.Timeout as exc:
            raise UpstreamServiceError(
                "Mapbox routing timed out.",
                code="timeout",
                status_code=504,
                provider=self.name,
            ) from exc
        except requests.RequestException as exc:
            raise UpstreamServiceError(
                f"Mapbox routing unreachable: {exc}",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            ) from exc

        if resp.status_code == 429:
            raise UpstreamServiceError(
                "Mapbox rate limit exceeded.",
                code="rate_limited",
                status_code=429,
                provider=self.name,
            )
        if resp.status_code >= 400:
            raise UpstreamServiceError(
                "Mapbox failed to generate routes.",
                code="upstream_error",
                status_code=502,
                provider=self.name,
            )
        return resp.json()

    def _parse(self, route: dict[str, Any], idx: int, source: str) -> RawRoute | None:
        raw_coords = (route.get("geometry") or {}).get("coordinates") or []
        if len(raw_coords) < 2:
            return None
        coords = [(float(lat), float(lon)) for lon, lat in raw_coords]
        dist_miles = float(route.get("distance", 0.0)) / METERS_PER_MILE
        dur_seconds = float(route.get("duration", 0.0))
        if dist_miles <= 0 or dur_seconds <= 0:
            return None
        via = _extract_osrm_road(route.get("legs") or [])
        return RawRoute(
            id=f"route-{idx}",
            label=f"Route {idx}" + (f" · {via}" if via else ""),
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
        data = self._call([origin, destination], alternatives=True)
        accepted: list[RawRoute] = []
        for i, r in enumerate(data.get("routes") or []):
            source = "native_primary" if i == 0 else "native_alternative"
            parsed = self._parse(r, len(accepted) + 1, source)
            if parsed and (not accepted or self._is_distinct(parsed, accepted)):
                accepted.append(parsed)
            if len(accepted) >= target_count:
                break

        if not accepted:
            raise UpstreamServiceError(
                "No drivable route found between those locations.",
                code="no_routes_found",
                status_code=404,
                provider=self.name,
            )

        fallback_used = False
        if len(accepted) < target_count:
            for frac, lateral in DETOUR_CANDIDATES:
                if len(accepted) >= target_count:
                    break
                wp = offset_waypoint(origin, destination, fraction_along=frac, lateral_fraction=lateral)
                try:
                    d = self._call([origin, wp, destination], alternatives=False)
                    raw_routes = d.get("routes") or []
                    if not raw_routes:
                        continue
                    parsed = self._parse(raw_routes[0], len(accepted) + 1, "waypoint_detour")
                    if parsed and self._is_distinct(parsed, accepted, threshold=0.80):
                        if parsed.distance_miles <= accepted[0].distance_miles * 2.1:
                            accepted.append(parsed)
                            fallback_used = True
                except UpstreamServiceError as exc:
                    logger.warning("Mapbox detour failed: %s", exc.message)

        for i, r in enumerate(accepted, start=1):
            r.id = f"route-{i}"
            r.label = f"Route {i}" + (f" · {r.via_summary}" if r.via_summary else "")

        return accepted, fallback_used
