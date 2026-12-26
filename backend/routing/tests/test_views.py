from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from rest_framework.test import APIClient

from routing.domain.models import GeocodeResult
from routing.providers.base import UpstreamServiceError


def test_health_endpoint():
    client = APIClient()
    resp = client.get("/api/health/")
    assert resp.status_code == 200
    assert resp.data["status"] == "ok"
    assert "providers" in resp.data


def test_geocode_short_query_returns_empty():
    client = APIClient()
    resp = client.get("/api/geocode/?q=a")
    assert resp.status_code == 200
    assert resp.data == {"results": []}


def test_geocode_endpoint_caches_results():
    client = APIClient()
    fake = [GeocodeResult(label="Chicago, Illinois, United States", lat=41.8781, lon=-87.6298, city="Chicago", state="Illinois", country="United States")]
    with patch("routing.views.build_default_geocoding_provider") as mock_factory:
        mock_factory.return_value.search.return_value = fake
        r1 = client.get("/api/geocode/?q=ChicagoUniqueCacheTest")
        r2 = client.get("/api/geocode/?q=ChicagoUniqueCacheTest")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert len(r1.data["results"]) == 1
        assert mock_factory.return_value.search.call_count == 1


def test_analyze_routes_validation_rejects_same_origin_and_dest():
    client = APIClient()
    dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    resp = client.post(
        "/api/routes/analyze/",
        {
            "origin": {"lat": 41.8781, "lon": -87.6298},
            "destination": {"lat": 41.8782, "lon": -87.6299},
            "departure_time": dep,
            "load_weight_lbs": 30000,
            "spacing_miles": 25,
        },
        format="json",
    )
    assert resp.status_code == 400
    assert resp.data["error"]["code"] == "validation_error"


def test_analyze_routes_validation_rejects_bad_spacing():
    client = APIClient()
    dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    resp = client.post(
        "/api/routes/analyze/",
        {
            "origin": {"lat": 41.8781, "lon": -87.6298},
            "destination": {"lat": 39.7392, "lon": -104.9903},
            "departure_time": dep,
            "load_weight_lbs": 30000,
            "spacing_miles": 15,
        },
        format="json",
    )
    assert resp.status_code == 400


def test_analyze_routes_maps_upstream_error():
    client = APIClient()
    dep = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    with patch(
        "routing.views.analyze_trip",
        side_effect=UpstreamServiceError(
            "Routing timed out", code="timeout", status_code=504, provider="valhalla"
        ),
    ):
        resp = client.post(
            "/api/routes/analyze/",
            {
                "origin": {"lat": 41.8781, "lon": -87.6298},
                "destination": {"lat": 39.7392, "lon": -104.9903},
                "departure_time": dep,
                "load_weight_lbs": 30000,
                "spacing_miles": 25,
            },
            format="json",
        )
    assert resp.status_code == 504
    assert resp.data["error"]["code"] == "timeout"
