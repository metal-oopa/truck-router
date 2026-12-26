from __future__ import annotations

import logging

import requests

from routing.domain.models import GeocodeResult

from .base import UpstreamServiceError, build_http_session

logger = logging.getLogger(__name__)


def _format_photon_label(props: dict) -> str:
    parts: list[str] = []
    name = (props.get("name") or "").strip()
    city = (props.get("city") or "").strip()
    state = (props.get("state") or "").strip()
    country = (props.get("country") or "").strip()

    for part in (name, city, state, country):
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


class PhotonGeocodingProvider:
    name = "photon"

    def __init__(
        self,
        base_url: str = "https://photon.komoot.io",
        nominatim_url: str = "https://nominatim.openstreetmap.org",
        user_agent: str = "WeatherAwareTruckRouter/1.0",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.nominatim_url = nominatim_url.rstrip("/")
        self.session = build_http_session(user_agent=user_agent)

    def search(self, query: str, limit: int = 6) -> list[GeocodeResult]:
        q = query.strip()
        if len(q) < 2:
            return []

        try:
            resp = self.session.get(
                f"{self.base_url}/api/",
                params={"q": q, "limit": limit, "lang": "en"},
                timeout=(4, 8),
            )
            if resp.status_code == 200:
                payload = resp.json()
                results: list[GeocodeResult] = []
                for feat in payload.get("features") or []:
                    coords = (feat.get("geometry") or {}).get("coordinates") or []
                    if len(coords) < 2:
                        continue
                    props = feat.get("properties") or {}
                    label = _format_photon_label(props)
                    if not label:
                        continue
                    results.append(
                        GeocodeResult(
                            label=label,
                            lat=round(float(coords[1]), 5),
                            lon=round(float(coords[0]), 5),
                            city=(props.get("city") or props.get("name") or ""),
                            state=(props.get("state") or ""),
                            country=(props.get("country") or ""),
                        )
                    )
                return results
            logger.warning("Photon returned status %s, trying fallback", resp.status_code)
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Photon geocode error: %s", exc)

        # Gentle single-request fallback to Nominatim only when Photon fails
        try:
            resp = self.session.get(
                f"{self.nominatim_url}/search",
                params={"q": q, "format": "jsonv2", "limit": limit, "addressdetails": 1},
                timeout=(4, 8),
            )
            if resp.status_code == 200:
                results = []
                for item in resp.json():
                    addr = item.get("address") or {}
                    results.append(
                        GeocodeResult(
                            label=str(item.get("display_name", "")),
                            lat=round(float(item["lat"]), 5),
                            lon=round(float(item["lon"]), 5),
                            city=(addr.get("city") or addr.get("town") or ""),
                            state=(addr.get("state") or ""),
                            country=(addr.get("country") or ""),
                        )
                    )
                return results
        except (requests.RequestException, ValueError, KeyError) as exc:
            logger.warning("Nominatim fallback error: %s", exc)

        raise UpstreamServiceError(
            "Location search is temporarily unavailable. Try again shortly.",
            code="upstream_error",
            status_code=502,
            provider=self.name,
        )
