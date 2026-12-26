import { Layers } from "lucide-react";
import { LAYER_LEGENDS } from "../lib/heatmapCanvas";
import type { HeatmapLayerMode } from "../types/api";

interface LayerControlProps {
  mode: HeatmapLayerMode;
  opacity: number;
  hasHeatmap: boolean;
  onModeChange: (mode: HeatmapLayerMode) => void;
  onOpacityChange: (val: number) => void;
}

const MODES: { id: HeatmapLayerMode; label: string }[] = [
  { id: "risk", label: "Risk" },
  { id: "wind", label: "Wind" },
  { id: "rain", label: "Rain" },
  { id: "snow", label: "Snow" },
  { id: "off", label: "Off" },
];

export function LayerControl({
  mode,
  opacity,
  hasHeatmap,
  onModeChange,
  onOpacityChange,
}: LayerControlProps) {
  const legend = mode !== "off" ? LAYER_LEGENDS[mode] : null;

  return (
    <div className="pointer-events-auto rounded-xl border border-line bg-surface/95 p-2.5 shadow-[0_4px_16px_rgba(20,32,46,0.1)] backdrop-blur-sm">
      <div className="flex items-center gap-1.5">
        <Layers className="h-3.5 w-3.5 shrink-0 text-ink-tertiary" />
        <div
          role="group"
          aria-label="Weather heatmap layer"
          className="flex gap-0.5 rounded-lg bg-surface-muted p-0.5"
        >
          {MODES.map((m) => {
            const active = mode === m.id;
            return (
              <button
                key={m.id}
                type="button"
                aria-pressed={active}
                onClick={() => onModeChange(m.id)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors ${
                  active
                    ? "bg-surface text-ink shadow-xs"
                    : "text-ink-secondary hover:text-ink"
                }`}
              >
                {m.label}
              </button>
            );
          })}
        </div>
      </div>

      {hasHeatmap && legend && (
        <div className="mt-2.5 space-y-1.5 border-t border-line pt-2">
          <div className="flex items-center justify-between text-[10px] font-medium text-ink-secondary">
            <span>{legend.title}</span>
            <span className="text-ink-tertiary tabular-nums">
              {Math.round(opacity * 100)}%
            </span>
          </div>
          <div
            className="h-2 w-full rounded-full"
            style={{ background: legend.gradientCss }}
          />
          <div className="flex justify-between text-[10px] text-ink-tertiary tabular-nums">
            {legend.ticks.map((t) => (
              <span key={t}>{t}</span>
            ))}
          </div>
          <input
            type="range"
            aria-label="Heatmap opacity"
            min={0.2}
            max={0.95}
            step={0.05}
            value={opacity}
            onChange={(e) => onOpacityChange(Number(e.target.value))}
            className="dispatch-slider w-full"
          />
        </div>
      )}
    </div>
  );
}
