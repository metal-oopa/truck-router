from datetime import datetime, timezone

from routing.domain.models import EvaluatedRoute, RiskLevel, RouteSummary
from routing.domain.ranker import rank_routes


def _make_route(
    route_id: str,
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    moderate: float = 0.0,
    low: float = 100.0,
    avg_score: float = 0.0,
    duration_seconds: float = 7200.0,
) -> EvaluatedRoute:
    summary = RouteSummary(
        miles_by_risk={
            "low": low,
            "moderate": moderate,
            "high": high,
            "severe": severe,
            "no_travel": no_travel,
        },
        avg_risk_score=avg_score,
        max_risk=RiskLevel.NO_TRAVEL if no_travel > 0 else RiskLevel.LOW,
        max_wind_mph=20.0,
        max_gust_mph=30.0,
        max_rain_in_hr=0.0,
        max_snow_in_hr=0.0,
        load_escalations_count=0,
    )
    return EvaluatedRoute(
        id=route_id,
        label=route_id.upper(),
        source="native_alternative",
        geometry_coords=[],
        distance_miles=low + moderate + high + severe + no_travel,
        duration_seconds=duration_seconds,
        eta_arrival_time=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        checkpoints=[],
        segments=[],
        summary=summary,
    )


def test_rank_prefers_no_travel_before_severe():
    r_nt = _make_route("nt", no_travel=10.0, severe=0.0, duration_seconds=5000)
    r_sev = _make_route("sev", no_travel=0.0, severe=50.0, duration_seconds=9000)
    ranked, all_nt = rank_routes([r_nt, r_sev])
    assert [r.id for r in ranked] == ["sev", "nt"]
    assert not all_nt
    assert ranked[0].is_recommended is True
    assert ranked[1].is_recommended is False
    assert "No Travel" in ranked[0].summary.recommendation_reason


def test_rank_prefers_fewest_severe_miles():
    r_a = _make_route("a", severe=25.0, high=0.0, duration_seconds=5000)
    r_b = _make_route("b", severe=0.0, high=100.0, duration_seconds=9000)
    ranked, _ = rank_routes([r_a, r_b])
    assert [r.id for r in ranked] == ["b", "a"]
    assert "Severe" in ranked[0].summary.recommendation_reason


def test_rank_prefers_fewest_high_miles():
    r_a = _make_route("a", high=50.0, avg_score=0.2, duration_seconds=5000)
    r_b = _make_route("b", high=10.0, avg_score=0.9, duration_seconds=9000)
    ranked, _ = rank_routes([r_a, r_b])
    assert [r.id for r in ranked] == ["b", "a"]
    assert "High" in ranked[0].summary.recommendation_reason


def test_rank_prefers_lowest_avg_risk():
    r_a = _make_route("a", avg_score=0.65, duration_seconds=5000)
    r_b = _make_route("b", avg_score=0.25, duration_seconds=9000)
    ranked, _ = rank_routes([r_a, r_b])
    assert [r.id for r in ranked] == ["b", "a"]
    assert "average risk" in ranked[0].summary.recommendation_reason


def test_rank_prefers_shortest_travel_time_on_tie():
    r_slow = _make_route("slow", avg_score=0.3, duration_seconds=9000)
    r_fast = _make_route("fast", avg_score=0.3, duration_seconds=7200)
    ranked, _ = rank_routes([r_slow, r_fast])
    assert [r.id for r in ranked] == ["fast", "slow"]
    assert "travel time" in ranked[0].summary.recommendation_reason


def test_rank_flags_all_routes_no_travel():
    r1 = _make_route("r1", no_travel=50.0, duration_seconds=7200)
    r2 = _make_route("r2", no_travel=20.0, duration_seconds=9000)
    ranked, all_nt = rank_routes([r1, r2])
    assert all_nt is True
    assert ranked[0].id == "r2"
    assert "all routes have No Travel" in ranked[0].summary.recommendation_reason
