import { ArrowLeft, CloudRain, ShieldAlert, Snowflake, Wind } from "lucide-react";
import { formatCompass, formatShortDateTime } from "../lib/format";
import { RISK_META } from "../lib/risk";
import type { Checkpoint, EvaluatedRoute } from "../types/api";

interface CheckpointTimelineProps {
  route: EvaluatedRoute;
  activeCheckpointIndex: number | null;
  onBack: () => void;
  onFocusCheckpoint: (cp: Checkpoint) => void;
}

export function CheckpointTimeline({
  route,
  activeCheckpointIndex,
  onBack,
  onFocusCheckpoint,
}: CheckpointTimelineProps) {
  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between border-b border-line bg-canvas px-4 py-2.5">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1 rounded px-1.5 py-1 text-xs font-medium text-brand hover:bg-brand-soft"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          All routes
        </button>
        <span className="truncate pl-2 text-xs font-semibold text-ink">
          {route.label}
        </span>
      </div>

      <div className="divide-y divide-line">
        {route.checkpoints.map((cp) => {
          const level = cp.risk?.level ?? "low";
          const meta = RISK_META[level];
          const active = cp.index === activeCheckpointIndex;

          return (
            <button
              key={cp.index}
              type="button"
              onClick={() => onFocusCheckpoint(cp)}
              className={`w-full px-4 py-2.5 text-left transition-colors ${
                active ? "bg-brand-soft/75" : "bg-surface hover:bg-canvas"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: meta.barColor }}
                  />
                  <span className="text-xs font-semibold text-ink tabular-nums">
                    Mile {cp.milepost.toFixed(1)}
                  </span>
                  <span className="text-[11px] text-ink-tertiary tabular-nums">
                    +{cp.hours_from_departure.toFixed(1)}h
                  </span>
                </div>
                <span
                  className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
                  style={{
                    backgroundColor: meta.bgColor,
                    color: meta.textColor,
                  }}
                >
                  {meta.label}
                </span>
              </div>

              <div className="mt-1 flex items-center justify-between text-[11px] text-ink-secondary tabular-nums">
                <span>{formatShortDateTime(cp.eta)}</span>
                <span>{cp.segment_miles.toFixed(1)} mi seg</span>
              </div>

              {cp.weather && (
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-ink-secondary tabular-nums">
                  <span className="inline-flex items-center gap-1">
                    <Wind className="h-3 w-3 text-ink-tertiary" />
                    {cp.weather.wind_mph.toFixed(1)} mph {formatCompass(cp.weather.wind_dir_deg)}
                    <span className="text-ink-tertiary">
                      (g {cp.weather.gust_mph.toFixed(0)})
                    </span>
                  </span>
                  {cp.weather.rain_in_hr > 0 && (
                    <span className="inline-flex items-center gap-1">
                      <CloudRain className="h-3 w-3 text-sky-600" />
                      {cp.weather.rain_in_hr.toFixed(2)} in/h
                    </span>
                  )}
                  {cp.weather.snow_in_hr > 0 && (
                    <span className="inline-flex items-center gap-1">
                      <Snowflake className="h-3 w-3 text-indigo-500" />
                      {cp.weather.snow_in_hr.toFixed(2)} in/h
                    </span>
                  )}
                </div>
              )}

              {cp.risk?.load_override_reason && (
                <div className="mt-1.5 flex items-start gap-1 rounded bg-risk-severe-bg/70 px-2 py-1 text-[10px] text-risk-severe">
                  <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0" />
                  <span>{cp.risk.load_override_reason}</span>
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
