import { CheckCircle2, ChevronRight, ShieldAlert, Wind } from "lucide-react";
import { formatDuration, formatMiles, formatShortDateTime } from "../lib/format";
import { RISK_META, RISK_ORDER } from "../lib/risk";
import type { EvaluatedRoute } from "../types/api";

interface RouteListProps {
  routes: EvaluatedRoute[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
  onOpenTimeline: (routeId: string) => void;
}

export function RouteList({
  routes,
  selectedRouteId,
  onSelectRoute,
  onOpenTimeline,
}: RouteListProps) {
  return (
    <div className="divide-y divide-line">
      {routes.map((route) => {
        const selected = route.id === selectedRouteId;
        const m = route.summary.miles_by_risk;
        const totalMiles = Math.max(
          1,
          RISK_ORDER.reduce((acc, lvl) => acc + (m[lvl] ?? 0), 0),
        );
        const maxMeta = RISK_META[route.summary.max_risk];

        return (
          <div
            key={route.id}
            role="button"
            tabIndex={0}
            aria-pressed={selected}
            onClick={() => onSelectRoute(route.id)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelectRoute(route.id);
              }
            }}
            className={`cursor-pointer px-4 py-3 transition-colors ${
              selected ? "bg-brand-soft/65" : "bg-surface hover:bg-canvas"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="truncate text-sm font-semibold text-ink">
                    {route.label}
                  </span>
                  {route.is_recommended && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-brand px-2 py-0.5 text-[11px] font-medium text-white">
                      <CheckCircle2 className="h-3 w-3" />
                      Recommended
                    </span>
                  )}
                </div>
                <p className="mt-0.5 text-xs text-ink-secondary tabular-nums">
                  {formatMiles(route.distance_miles)} · {formatDuration(route.duration_seconds)} · ETA{" "}
                  {formatShortDateTime(route.eta_arrival_time)}
                </p>
              </div>
              <span
                className="shrink-0 rounded-md px-2 py-0.5 text-[11px] font-semibold"
                style={{
                  backgroundColor: maxMeta.bgColor,
                  color: maxMeta.textColor,
                }}
              >
                {maxMeta.label}
              </span>
            </div>

            {/* Stacked distance-proportional risk-mile bar */}
            <div
              className="mt-2.5 flex h-2.5 w-full overflow-hidden rounded-full bg-surface-muted"
              aria-label="Route risk distribution by mileage"
              title={RISK_ORDER.filter((l) => (m[l] ?? 0) > 0)
                .map((l) => `${RISK_META[l].label}: ${m[l].toFixed(1)} mi`)
                .join(" | ")}
            >
              {RISK_ORDER.map((level) => {
                const miles = m[level] ?? 0;
                if (miles <= 0) return null;
                const pct = (miles / totalMiles) * 100;
                return (
                  <div
                    key={level}
                    style={{
                      width: `${pct}%`,
                      backgroundColor: RISK_META[level].barColor,
                    }}
                  />
                );
              })}
            </div>

            {/* Key metrics row */}
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-secondary tabular-nums">
              {m.no_travel > 0 && (
                <span className="font-semibold text-risk-no-travel">
                  NT {m.no_travel.toFixed(1)} mi
                </span>
              )}
              {m.severe > 0 && (
                <span className="font-semibold text-risk-severe">
                  Sev {m.severe.toFixed(1)} mi
                </span>
              )}
              {m.high > 0 && (
                <span className="font-semibold text-risk-high">
                  High {m.high.toFixed(1)} mi
                </span>
              )}
              <span>Avg risk {route.summary.avg_risk_score.toFixed(2)}</span>
              <span className="inline-flex items-center gap-0.5">
                <Wind className="h-3 w-3 text-ink-tertiary" />
                {route.summary.max_wind_mph.toFixed(0)} mph
              </span>
              {route.summary.load_escalations_count > 0 && (
                <span className="inline-flex items-center gap-0.5 font-medium text-risk-severe">
                  <ShieldAlert className="h-3 w-3" />
                  {route.summary.load_escalations_count} load{" "}
                  {route.summary.load_escalations_count === 1 ? "escalation" : "escalations"}
                </span>
              )}
            </div>

            {route.summary.recommendation_reason && (
              <p className="mt-1.5 text-[11px] leading-snug text-ink-secondary">
                {route.summary.recommendation_reason}
              </p>
            )}

            <div className="mt-2 flex items-center justify-between">
              <span className="text-[11px] text-ink-tertiary tabular-nums">
                {route.checkpoints.length} checkpoints
              </span>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectRoute(route.id);
                  onOpenTimeline(route.id);
                }}
                className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[11px] font-medium text-brand hover:bg-brand-soft"
              >
                Inspect checkpoints
                <ChevronRight className="h-3 w-3" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
