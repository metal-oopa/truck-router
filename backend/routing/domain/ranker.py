from __future__ import annotations

from typing import Sequence

from .models import Checkpoint, EvaluatedRoute, RISK_ORDER, RiskLevel, RouteSummary


def summarize_checkpoints(checkpoints: Sequence[Checkpoint]) -> RouteSummary:
    """Aggregate checkpoint weather & risk into route-level mileage and hazard metrics."""
    miles_raw: dict[RiskLevel, float] = {level: 0.0 for level in RISK_ORDER}
    total_miles = 0.0
    weighted_score_sum = 0.0
    max_risk = RiskLevel.LOW
    max_wind = 0.0
    max_gust = 0.0
    max_rain = 0.0
    max_snow = 0.0
    load_escalations = 0

    for cp in checkpoints:
        seg = max(0.0, cp.segment_miles)
        total_miles += seg
        if cp.risk is not None:
            miles_raw[cp.risk.level] += seg
            weighted_score_sum += seg * cp.risk.score
            if cp.risk.score > max_risk.score:
                max_risk = cp.risk.level
            if cp.risk.load_override_reason is not None:
                load_escalations += 1
        if cp.weather is not None:
            max_wind = max(max_wind, cp.weather.wind_mph)
            max_gust = max(max_gust, cp.weather.gust_mph)
            max_rain = max(max_rain, cp.weather.rain_in_hr)
            max_snow = max(max_snow, cp.weather.snow_in_hr)

    avg_score = (weighted_score_sum / total_miles) if total_miles > 1e-9 else 0.0

    miles_by_risk = {level.value: round(miles_raw[level], 1) for level in RISK_ORDER}
    return RouteSummary(
        miles_by_risk=miles_by_risk,
        avg_risk_score=round(avg_score, 2),
        max_risk=max_risk,
        max_wind_mph=round(max_wind, 1),
        max_gust_mph=round(max_gust, 1),
        max_rain_in_hr=round(max_rain, 2),
        max_snow_in_hr=round(max_snow, 2),
        load_escalations_count=load_escalations,
    )


def route_sort_key(route: EvaluatedRoute) -> tuple[float, float, float, float, float]:
    """Deterministic recommendation sort key (ascending = better).

    Order:
    1. Fewest No Travel miles (safety extension so impassable routes never beat drivable ones)
    2. Fewest Severe miles
    3. Fewest High miles
    4. Lowest distance-weighted average risk score
    5. Shortest travel time (duration_seconds)
    """
    m = route.summary.miles_by_risk
    return (
        m.get(RiskLevel.NO_TRAVEL.value, 0.0),
        m.get(RiskLevel.SEVERE.value, 0.0),
        m.get(RiskLevel.HIGH.value, 0.0),
        route.summary.avg_risk_score,
        route.duration_seconds,
    )


def _format_duration_diff(seconds: float) -> str:
    mins = int(round(abs(seconds) / 60.0))
    if mins < 1:
        return "similar ETA"
    hours, rem = divmod(mins, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if rem:
        parts.append(f"{rem}m")
    return " ".join(parts) + (" faster" if seconds < 0 else " slower")


def _explain_win(winner: EvaluatedRoute, runner_up: EvaluatedRoute) -> str:
    wm = winner.summary.miles_by_risk
    rm = runner_up.summary.miles_by_risk
    diff_sec = winner.duration_seconds - runner_up.duration_seconds
    time_note = _format_duration_diff(diff_sec)

    nt_w, nt_r = wm["no_travel"], rm["no_travel"]
    sev_w, sev_r = wm["severe"], rm["severe"]
    hi_w, hi_r = wm["high"], rm["high"]

    if nt_w < nt_r:
        return f"Fewest No Travel miles ({nt_w:.1f} vs {nt_r:.1f} mi); {time_note} than {runner_up.label}"
    if sev_w < sev_r:
        return f"Fewest Severe miles ({sev_w:.1f} vs {sev_r:.1f} mi); {time_note} than {runner_up.label}"
    if hi_w < hi_r:
        return f"Fewest High miles ({hi_w:.1f} vs {hi_r:.1f} mi); {time_note} than {runner_up.label}"
    if winner.summary.avg_risk_score < runner_up.summary.avg_risk_score:
        return (
            f"Lowest average risk ({winner.summary.avg_risk_score:.2f} vs "
            f"{runner_up.summary.avg_risk_score:.2f}); {time_note} than {runner_up.label}"
        )
    return f"Shortest travel time with tied weather risk ({time_note} than {runner_up.label})"


def rank_routes(routes: Sequence[EvaluatedRoute]) -> tuple[list[EvaluatedRoute], bool]:
    """Sort routes from safest/best to worst, assign ranks, flags, and rationale.

    Returns (ranked_routes, all_routes_no_travel).
    """
    if not routes:
        return [], False

    ordered = sorted(routes, key=route_sort_key)
    for idx, r in enumerate(ordered):
        r.rank = idx + 1
        r.is_recommended = idx == 0

    all_no_travel = all(
        r.summary.miles_by_risk.get(RiskLevel.NO_TRAVEL.value, 0.0) > 0 for r in ordered
    )

    if len(ordered) == 1:
        ordered[0].summary.recommendation_reason = (
            "Only distinct drivable route found between origin and destination"
        )
    else:
        winner = ordered[0]
        runner_up = ordered[1]
        base_reason = _explain_win(winner, runner_up)
        if all_no_travel:
            winner.summary.recommendation_reason = (
                f"Least hazardous option, but all routes have No Travel segments. {base_reason}"
            )
        else:
            winner.summary.recommendation_reason = base_reason

        for other in ordered[1:]:
            om = other.summary.miles_by_risk
            wm = winner.summary.miles_by_risk
            if om["no_travel"] > wm["no_travel"]:
                other.summary.recommendation_reason = (
                    f"+{om['no_travel'] - wm['no_travel']:.1f} mi No Travel vs recommended"
                )
            elif om["severe"] > wm["severe"]:
                other.summary.recommendation_reason = (
                    f"+{om['severe'] - wm['severe']:.1f} mi Severe vs recommended"
                )
            elif om["high"] > wm["high"]:
                other.summary.recommendation_reason = (
                    f"+{om['high'] - wm['high']:.1f} mi High vs recommended"
                )
            elif other.summary.avg_risk_score > winner.summary.avg_risk_score:
                other.summary.recommendation_reason = (
                    f"Higher avg risk ({other.summary.avg_risk_score:.2f} vs "
                    f"{winner.summary.avg_risk_score:.2f})"
                )
            else:
                other.summary.recommendation_reason = _format_duration_diff(
                    other.duration_seconds - winner.duration_seconds
                ) + " than recommended"

    return ordered, all_no_travel
