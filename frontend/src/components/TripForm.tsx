import { ArrowUpDown, Loader2 } from "lucide-react";
import { WEIGHT_PRESETS } from "../lib/presets";
import type { LocationPoint, SpacingMiles } from "../types/api";
import { LocationInput } from "./LocationInput";

interface TripFormProps {
  origin: LocationPoint | null;
  destination: LocationPoint | null;
  departureLocal: string;
  loadWeightLbs: number;
  spacingMiles: SpacingMiles;
  isLoading: boolean;
  loadingStage: string;
  errorMessage: string | null;
  onOriginChange: (p: LocationPoint | null) => void;
  onDestinationChange: (p: LocationPoint | null) => void;
  onSwap: () => void;
  onDepartureChange: (val: string) => void;
  onLoadWeightChange: (val: number) => void;
  onSpacingChange: (val: SpacingMiles) => void;
  onSubmit: () => void;
}

const SPACING_OPTIONS: SpacingMiles[] = [10, 25, 50];

export function TripForm({
  origin,
  destination,
  departureLocal,
  loadWeightLbs,
  spacingMiles,
  isLoading,
  loadingStage,
  errorMessage,
  onOriginChange,
  onDestinationChange,
  onSwap,
  onDepartureChange,
  onLoadWeightChange,
  onSpacingChange,
  onSubmit,
}: TripFormProps) {
  const canSubmit = Boolean(origin && destination && departureLocal && !isLoading);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (canSubmit) onSubmit();
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3 border-b border-line px-4 py-3.5">
      <div className="relative space-y-2.5">
        <LocationInput
          label="Origin"
          placeholder="Search city or terminal"
          value={origin}
          dotColor="#0f4c81"
          onChange={onOriginChange}
        />
        <LocationInput
          label="Destination"
          placeholder="Search destination"
          value={destination}
          dotColor="#dc2626"
          onChange={onDestinationChange}
        />
        <button
          type="button"
          onClick={onSwap}
          aria-label="Swap origin and destination"
          title="Swap origin and destination"
          className="absolute right-0 top-7 flex h-7 w-7 items-center justify-center rounded-full border border-line bg-surface text-ink-secondary shadow-xs transition-colors hover:bg-surface-muted hover:text-ink"
        >
          <ArrowUpDown className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="grid grid-cols-1 gap-2.5">
        <div>
          <label
            htmlFor="departure-input"
            className="mb-1 block text-xs font-medium text-ink-secondary"
          >
            Departure date and time
          </label>
          <input
            id="departure-input"
            type="datetime-local"
            value={departureLocal}
            onChange={(e) => onDepartureChange(e.target.value)}
            className="w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink tabular-nums focus:border-brand focus:outline-none"
          />
        </div>

        <div>
          <div className="mb-1 flex items-baseline justify-between">
            <label
              htmlFor="weight-input"
              className="text-xs font-medium text-ink-secondary"
            >
              Load weight
            </label>
            <span className="text-xs font-semibold text-ink tabular-nums">
              {Math.round(loadWeightLbs).toLocaleString()} lb
            </span>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="range"
              aria-label="Load weight slider"
              min={0}
              max={80000}
              step={1000}
              value={Math.min(80000, loadWeightLbs)}
              onChange={(e) => onLoadWeightChange(Number(e.target.value))}
              className="dispatch-slider flex-1"
            />
            <input
              id="weight-input"
              type="number"
              min={0}
              max={120000}
              step={500}
              value={loadWeightLbs}
              onChange={(e) => {
                const n = Number(e.target.value);
                if (!Number.isNaN(n)) {
                  onLoadWeightChange(Math.max(0, Math.min(120000, n)));
                }
              }}
              className="w-20 rounded-md border border-line bg-surface px-2 py-1 text-right text-xs text-ink tabular-nums focus:border-brand focus:outline-none"
            />
          </div>
          <div className="mt-1.5 flex gap-1.5">
            {WEIGHT_PRESETS.map((preset) => {
              const active = loadWeightLbs === preset.value;
              return (
                <button
                  key={preset.value}
                  type="button"
                  onClick={() => onLoadWeightChange(preset.value)}
                  className={`flex-1 rounded-md border px-1.5 py-1 text-[11px] font-medium tabular-nums transition-colors ${
                    active
                      ? "border-brand bg-brand-soft text-brand"
                      : "border-line bg-surface text-ink-secondary hover:bg-surface-muted"
                  }`}
                >
                  {preset.label}
                </button>
              );
            })}
          </div>
          <p className="mt-1 text-[11px] leading-tight text-ink-tertiary">
            Crosswind escalations trigger above 30,000 lb (45–54 mph) and 40,000 lb (35–44 mph).
          </p>
        </div>

        <div>
          <span className="mb-1 block text-xs font-medium text-ink-secondary">
            Checkpoint spacing
          </span>
          <div
            role="group"
            aria-label="Checkpoint spacing in miles"
            className="grid grid-cols-3 gap-1 rounded-lg border border-line bg-surface-muted p-0.5"
          >
            {SPACING_OPTIONS.map((opt) => {
              const active = spacingMiles === opt;
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => onSpacingChange(opt)}
                  aria-pressed={active}
                  className={`rounded-md py-1 text-xs font-medium tabular-nums transition-colors ${
                    active
                      ? "bg-surface text-ink shadow-xs"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  {opt} mi
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-risk-severe-bg px-3 py-2 text-xs text-risk-severe"
        >
          {errorMessage}
        </div>
      )}

      <button
        type="submit"
        disabled={!canSubmit}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-hover disabled:cursor-not-allowed disabled:bg-line-strong disabled:text-ink-tertiary"
      >
        {isLoading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>{loadingStage || "Analyzing routes..."}</span>
          </>
        ) : (
          <span>Analyze routes</span>
        )}
      </button>
    </form>
  );
}
