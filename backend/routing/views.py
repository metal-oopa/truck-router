from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from routing.domain.models import LatLon
from routing.serializers import AnalyzeRoutesRequestSerializer
from routing.services.analyzer import (
    analyze_trip,
    build_default_geocoding_provider,
    build_default_routing_provider,
    build_default_weather_provider,
)


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        routing_name = (
            "mapbox"
            if settings.ROUTING_PROVIDER == "mapbox" and settings.MAPBOX_ACCESS_TOKEN
            else settings.ROUTING_PROVIDER
        )
        return Response(
            {
                "status": "ok",
                "providers": {
                    "routing": routing_name,
                    "geocoding": "photon",
                    "weather": "open-meteo",
                },
            }
        )


class GeocodeView(APIView):
    def get(self, request: Request) -> Response:
        query = (request.query_params.get("q") or "").strip()
        try:
            limit = max(1, min(10, int(request.query_params.get("limit", 6))))
        except ValueError:
            limit = 6

        if len(query) < 2:
            return Response({"results": []})

        cache_key = "wtrouter:geo:" + hashlib.sha256(
            f"{query.lower()}:{limit}".encode("utf-8")
        ).hexdigest()[:24]
        cached = cache.get(cache_key)
        if cached is not None:
            return Response({"results": cached})

        provider = build_default_geocoding_provider()
        results = [
            {
                "label": r.label,
                "lat": r.lat,
                "lon": r.lon,
                "city": r.city,
                "state": r.state,
                "country": r.country,
            }
            for r in provider.search(query, limit=limit)
        ]
        cache.set(cache_key, results, settings.CACHE_GEOCODE_TTL)
        return Response({"results": results})


class AnalyzeRoutesView(APIView):
    def post(self, request: Request) -> Response:
        serializer = AnalyzeRoutesRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        origin = LatLon(lat=data["origin"]["lat"], lon=data["origin"]["lon"])
        destination = LatLon(lat=data["destination"]["lat"], lon=data["destination"]["lon"])

        result = analyze_trip(
            origin=origin,
            destination=destination,
            departure_time=data["departure_time"],
            load_weight_lbs=data["load_weight_lbs"],
            spacing_miles=int(data["spacing_miles"]),
            routing_provider=None,
            weather_provider=build_default_weather_provider(),
        )
        return Response(result)
