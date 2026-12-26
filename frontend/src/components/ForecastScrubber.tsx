import { Pause, Play, Truck } from "lucide-react";
import { formatShortDateTime } from "../lib/format";
import { RISK_META, scoreToRiskLevel } from "../lib/risk";

interface ForecastScrubberProps {
  timestamps: string[];
  peakRisks: number[]; // length 49, scores 0..4
  hour: number;
  isPlaying: boolean;
  trackTruck: boolean;
  onHourChange: (hour: number) => void;
  onTogglePlay: () => void;
  onToggleTrackTruck: () => void;
}

export function ForecastScrubber({
  timestamps,
  peakRisks,
  hour,
  isPlaying,
  trackTruck,
  onHourChange,
  onTogglePlay,
  onToggleTrackTruck,
}: ForecastScrubberProps) {
  const maxHour = Math.max(0, timestamps.length - 1);
  const currentTs = timestamps[hour] ?? timestamps[0];
  const peakScore = peakRisks[hour] ?? 0;
  const peakMeta = RISK_META[scoreToRiskLevel(peakScore)];

  return (
    <div
      aria-label="48-hour corridor weather forecast timeline"
      className="pointer-events-auto w-full max-w-[640px] rounded-xl border border-line bg-surface/95 px-3.5 py-2.5 shadow-[0_6px_22px_rgba(20,32,46,0.14)] backdrop-blur-sm"
    >
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onTogglePlay}
          aria-label={isPlaying ? "Pause forecast playback" : "Play 48-hour forecast"}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand text-white transition-colors hover:bg-brand-hover"
        >
          {isPlaying ? (
            <Pause className="h-3.5 w-3.5" />
          ) : (
            <Play className="ml-0.5 h-3.5 w-3.5" />
          )}
        </button>

        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <div className="flex items-center gap-2 tabular-nums">
              <span className="font-semibold text-ink">+{hour}h</span>
              {currentTs && (
                <span className="text-ink-secondary">
                  {formatShortDateTime(currentTs)}
                </span>
              )}
              <span
                className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
                style={{
                  backgroundColor: peakMeta.bgColor,
                  color: peakMeta.textColor,
                }}
              >
                Peak: {peakMeta.label}
              </span>
            </div>

            <button
              type="button"
              onClick={onToggleTrackTruck}
              aria-pressed={trackTruck}
              className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium transition-colors ${
                trackTruck
                  ? "border-brand bg-brand-soft text-brand"
                  : "border-line bg-surface text-ink-secondary hover:text-ink"
              }`}
            >
              <Truck className="h-3 w-3" />
              Truck at +{hour}h
            </button>
          </div>

          {/* Peak corridor risk sparkline behind the 0-48h slider */}
          <div className="relative flex h-9 items-end overflow-hidden rounded-md border border-line bg-canvas px-0.5 pt-1">
            <div
              aria-hidden="true"
              className="pointer-events-none flex h-full w-full items-end gap-[2px]"
            >
              {peakRisks.map((score, idx) => {
                const level = scoreToRiskLevel(score);
                const meta = RISK_META[level];
                const heightPct = score === 0 ? 18 : 26 + score * 18.5;
                const active = idx === hour;
                return (
                  <div
                    key={idx}
                    className="flex-1 rounded-t-[2px] transition-opacity"
                    style={{
                      height: `${heightPct}%`,
                      backgroundColor: meta.barColor,
                      opacity: active ? 1 : idx < hour ? 0.65 : 0.42,
                    }}
                  />
                );
              })}
            </div>
            <input
              type="range"
              min={0}
              max={maxHour}
              step={1}
              value={hour}
              aria-label="Forecast hour offset from departure"
              onChange={(e) => onHourChange(Number(e.target.value))}
              className="sparkline-range absolute inset-0 h-full w-full"
            />
          </div>

          <div className="mt-0.5 flex justify-between text-[10px] text-ink-tertiary tabular-nums">
            <span>Departure (0h)</span>
            <span>+12h</span>
            <span>+24h</span>
            <span>+36h</span>
            <span>+{maxHour}h</span>
          </div>
        </div>
      </div>
    </div>
  );
}
