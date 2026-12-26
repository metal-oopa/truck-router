from datetime import datetime, timedelta, timezone

from django.core.cache import cache

from routing.domain.models import LatLon, RawRoute, WeatherSample
from routing.providers.base import PointHourlySeries, UpstreamServiceError
from routing.providers.open_meteo import OpenMeteoWeatherProvider
from routing.services.analyzer import analyze_trip


class FakeRoutingProvider:
    name = "fake-routing"

    def __init__(self, routes: list[RawRoute], fail_with: UpstreamServiceError | None = None):
        self.routes = routes
        self.fail_with = fail_with
        self.calls = 0

    def get_routes(self, origin: LatLon, destination: LatLon, target_count: int = 3):
        self.calls += 1
        if self.fail_with:
            raise self.fail_with
        return self.routes[:target_count], False


class FakeWeatherProvider:
    name = "fake-weather"

    def __init__(self, wind_by_lat_fn):
        self.wind_by_lat_fn = wind_by_lat_fn
        self.calls = 0

    def fetch_hourly_series(self, points, start_dt, end_dt):
        self.calls += 1
        base = start_dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        times = [(base + timedelta(hours=h)).timestamp() for h in range(60)]
        series_list = []
        for p in points:
            wind = self.wind_by_lat_fn(p.lat)
            series_list.append(
                PointHourlySeries(
                    times_epoch=times,
                    wind_mph=[wind] * len(times),
                    gust_mph=[wind + 8.0] * len(times),
                    wind_dir_deg=[270.0] * len(times),
                    rain_in_hr=[0.0] * len(times),
                    snow_in_hr=[0.0] * len(times),
                    temp_f=[35.0] * len(times),
                )
            )
        return series_list

    def sample_at_eta(self, series: PointHourlySeries, eta: datetime) -> WeatherSample:
        return WeatherSample(
            wind_mph=series.wind_mph[0],
            gust_mph=series.gust_mph[0],
            wind_dir_deg=series.wind_dir_deg[0],
            rain_in_hr=series.rain_in_hr[0],
            snow_in_hr=series.snow_in_hr[0],
            temp_f=series.temp_f[0],
        )


def test_analyze_trip_recommends_safer_route_under_heavy_load():
    cache.clear()
    # North route (lat ~42) has 38 mph wind -> High under <=40k lb, Severe under >40k lb!
    # South route (lat ~39) has 18 mph wind -> Low, slightly slower
    r_fast_windy = RawRoute(
        id="route-1",
        label="Route 1 · I-80",
        source="native_primary",
        coordinates=[(42.0, -90.0), (42.0, -91.5), (42.0, -93.0)],
        distance_miles=150.0,
        duration_seconds=8400.0,
        via_summary="I-80",
    )
    r_slow_calm = RawRoute(
        id="route-2",
        label="Route 2 · I-70",
        source="native_alternative",
        coordinates=[(39.0, -90.0), (39.0, -91.5), (39.0, -93.0)],
        distance_miles=170.0,
        duration_seconds=9600.0,
        via_summary="I-70",
    )
    rp = FakeRoutingProvider([r_fast_windy, r_slow_calm])
    wp = FakeWeatherProvider(wind_by_lat_fn=lambda lat: 38.0 if lat >= 41.0 else 18.0)

    dep = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)
    result = analyze_trip(
        origin=LatLon(42.0, -90.0),
        destination=LatLon(42.0, -93.0),
        departure_time=dep,
        load_weight_lbs=45_000,
        spacing_miles=50,
        routing_provider=rp,
        weather_provider=wp,
    )

    assert result["recommended_route_id"] == "route-2"
    windy = next(r for r in result["routes"] if r["id"] == "route-1")
    assert windy["summary"]["max_risk"] == "severe"
    assert windy["summary"]["load_escalations_count"] > 0
    assert len(result["heatmap"]["timestamps"]) == 49
    assert len(result["heatmap"]["hourly_corridor_peak_risk"]) == 49


def test_analyze_trip_falls_back_to_secondary_routing_provider():
    cache.clear()
    primary = FakeRoutingProvider(
        [],
        fail_with=UpstreamServiceError("timeout", code="timeout", status_code=504, provider="valhalla"),
    )
    fallback = FakeRoutingProvider(
        [
            RawRoute(
                id="route-1",
                label="Route 1",
                source="native_primary",
                coordinates=[(40.0, -90.0), (40.0, -91.0)],
                distance_miles=60.0,
                duration_seconds=3600.0,
            )
        ]
    )
    wp = FakeWeatherProvider(wind_by_lat_fn=lambda _: 10.0)
    result = analyze_trip(
        origin=LatLon(40.0, -90.0),
        destination=LatLon(40.0, -91.0),
        departure_time=datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc),
        load_weight_lbs=20_000,
        spacing_miles=25,
        routing_provider=primary,
        weather_provider=wp,
        fallback_routing_provider=fallback,
    )
    assert result["request_meta"]["routing_provider"] == "fake-routing"
    assert result["request_meta"]["fallback_routes_used"] is True


def test_open_meteo_sample_at_eta_interpolates_wind_and_uses_enclosing_precip_bucket():
    provider = OpenMeteoWeatherProvider()
    t0 = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc).timestamp()
    t1 = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc).timestamp()
    series = PointHourlySeries(
        times_epoch=[t0, t1],
        wind_mph=[20.0, 40.0],
        gust_mph=[30.0, 50.0],
        wind_dir_deg=[350.0, 10.0],
        rain_in_hr=[0.0, 0.40],
        snow_in_hr=[0.0, 0.0],
        temp_f=[30.0, 34.0],
    )
    mid_eta = datetime(2026, 12, 27, 8, 30, tzinfo=timezone.utc)
    sample = provider.sample_at_eta(series, mid_eta)
    assert sample.wind_mph == 30.0
    assert sample.gust_mph == 40.0
    assert sample.wind_dir_deg == 0.0  # Circular interpolation across 360°!
    assert sample.rain_in_hr == 0.40  # Enclosing (08:00, 09:00] bucket
    assert sample.temp_f == 32.0


def test_analyze_trip_supplements_when_primary_returns_fewer_than_three():
    cache.clear()
    primary = FakeRoutingProvider(
        [
            RawRoute(
                id="route-1",
                label="Route 1 · I-80",
                source="native_primary",
                coordinates=[(41.8, -87.6), (41.2, -95.9), (39.7, -104.9)],
                distance_miles=1000.0,
                duration_seconds=56000.0,
                via_summary="I-80",
            ),
            RawRoute(
                id="route-2",
                label="Route 2 · I-90",
                source="native_alternative",
                coordinates=[(41.8, -87.6), (43.5, -96.7), (39.7, -104.9)],
                distance_miles=1090.0,
                duration_seconds=61000.0,
                via_summary="I-90",
            ),
        ]
    )
    fallback = FakeRoutingProvider(
        [
            # Duplicate of route-1 -> should be ignored
            RawRoute(
                id="route-1",
                label="Route 1 · I-80",
                source="native_primary",
                coordinates=[(41.8, -87.6), (41.2, -95.9), (39.7, -104.9)],
                distance_miles=1002.0,
                duration_seconds=57000.0,
                via_summary="I-80",
            ),
            # Distinct southern corridor -> should be appended as route-3!
            RawRoute(
                id="route-2",
                label="Route 2 · I-70",
                source="waypoint_detour",
                coordinates=[(41.8, -87.6), (39.1, -94.6), (39.7, -104.9)],
                distance_miles=1080.0,
                duration_seconds=60000.0,
                via_summary="I-70",
            ),
        ]
    )
    wp = FakeWeatherProvider(wind_by_lat_fn=lambda _: 12.0)
    result = analyze_trip(
        origin=LatLon(41.8, -87.6),
        destination=LatLon(39.7, -104.9),
        departure_time=datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc),
        load_weight_lbs=35_000,
        spacing_miles=50,
        routing_provider=primary,
        weather_provider=wp,
        fallback_routing_provider=fallback,
    )
    assert len(result["routes"]) == 3
    assert result["request_meta"]["fallback_routes_used"] is True
    assert {r["via_summary"] for r in result["routes"]} == {"I-80", "I-90", "I-70"}
