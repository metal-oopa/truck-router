import { useState } from "react";
import { ChevronDown, ChevronUp, Route } from "lucide-react";
import { CORRIDOR_PRESETS, type CorridorPreset } from "../lib/presets";
import type {
  AnalyzeResponse,
  Checkpoint,
  LocationPoint,
  SpacingMiles,
} from "../types/api";
import { AdvisoryBanner } from "./AdvisoryBanner";
import { CheckpointTimeline } from "./CheckpointTimeline";
import { RouteList } from "./RouteList";
import { TripForm } from "./TripForm";

interface DispatchRailProps {
  origin: LocationPoint | null;
  destination: LocationPoint | null;
  departureLocal: string;
  loadWeightLbs: number;
  spacingMiles: SpacingMiles;
  isLoading: boolean;
  loadingStage: string;
  errorMessage: string | null;
  analysis: AnalyzeResponse | null;
  selectedRouteId: string | null;
  activeCheckpointIndex: number | null;
  onOriginChange: (p: LocationPoint | null) => void;
  onDestinationChange: (p: LocationPoint | null) => void;
  onSwap: () => void;
  onDepartureChange: (val: string) => void;
  onLoadWeightChange: (val: number) => void;
  onSpacingChange: (val: SpacingMiles) => void;
  onSubmit: () => void;
  onPresetSelect: (preset: CorridorPreset) => void;
  onSelectRoute: (routeId: string) => void;
  onFocusCheckpoint: (cp: Checkpoint) => void;
}

export function DispatchRail({
  origin,
  destination,
  departureLocal,
  loadWeightLbs,
  spacingMiles,
  isLoading,
  loadingStage,
  errorMessage,
  analysis,
  selectedRouteId,
  activeCheckpointIndex,
  onOriginChange,
  onDestinationChange,
  onSwap,
  onDepartureChange,
  onLoadWeightChange,
  onSpacingChange,
  onSubmit,
  onPresetSelect,
  onSelectRoute,
  onFocusCheckpoint,
}: DispatchRailProps) {
  const [timelineRouteId, setTimelineRouteId] = useState<string | null>(null);
  const [mobileExpanded, setMobileExpanded] = useState(true);

  const timelineRoute =
    analysis?.routes.find((r) => r.id === timelineRouteId) ?? null;

  return (
    <aside
      aria-label="Trip planning and route comparison"
      className={`fixed bottom-0 left-0 right-0 z-30 flex flex-col border-t border-line bg-surface shadow-[0_-4px_20px_rgba(20,32,46,0.08)] transition-[max-height] duration-200 md:static md:h-full md:w-[376px] md:shrink-0 md:border-r md:border-t-0 md:shadow-none ${
        mobileExpanded ? "max-h-[78dvh]" : "max-h-14"
      } md:max-h-none`}
    >
      {/* Header bar */}
      <div className="flex shrink-0 items-center justify-between border-b border-line px-4 py-3">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand text-white">
            <Route className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold leading-none text-ink">
              Weather Route
            </h1>
            <p className="mt-0.5 text-[11px] leading-none text-ink-tertiary">
              Truck weather dispatch
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileExpanded((prev) => !prev)}
          aria-expanded={mobileExpanded}
          aria-label={mobileExpanded ? "Collapse panel" : "Expand panel"}
          className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs font-medium text-ink-secondary md:hidden"
        >
          {mobileExpanded ? (
            <>
              Map <ChevronDown className="h-3.5 w-3.5" />
            </>
          ) : (
            <>
              Routes <ChevronUp className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </div>

      {/* Scrollable body */}
      <div className="flex-1 overflow-y-auto">
        {timelineRoute ? (
          <CheckpointTimeline
            route={timelineRoute}
            activeCheckpointIndex={activeCheckpointIndex}
            onBack={() => setTimelineRouteId(null)}
            onFocusCheckpoint={(cp) => {
              onFocusCheckpoint(cp);
              setMobileExpanded(false);
            }}
          />
        ) : (
          <>
            <TripForm
              origin={origin}
              destination={destination}
              departureLocal={departureLocal}
              loadWeightLbs={loadWeightLbs}
              spacingMiles={spacingMiles}
              isLoading={isLoading}
              loadingStage={loadingStage}
              errorMessage={errorMessage}
              onOriginChange={onOriginChange}
              onDestinationChange={onDestinationChange}
              onSwap={onSwap}
              onDepartureChange={onDepartureChange}
              onLoadWeightChange={onLoadWeightChange}
              onSpacingChange={onSpacingChange}
              onSubmit={() => {
                setTimelineRouteId(null);
                onSubmit();
              }}
            />

            {isLoading && !analysis && (
              <div className="space-y-3 px-4 py-4">
                {[0, 1, 2].map((i) => (
                  <div
                    key={i}
                    className="animate-pulse space-y-2 rounded-lg border border-line p-3"
                  >
                    <div className="h-3.5 w-2/3 rounded bg-surface-muted" />
                    <div className="h-2.5 w-1/2 rounded bg-surface-muted" />
                    <div className="h-2.5 w-full rounded-full bg-surface-muted" />
                  </div>
                ))}
              </div>
            )}

            {analysis && (
              <>
                <AdvisoryBanner
                  allNoTravel={analysis.request_meta.all_routes_no_travel}
                  fallbackUsed={analysis.request_meta.fallback_routes_used}
                  routeCount={analysis.request_meta.route_count}
                  routingProvider={analysis.request_meta.routing_provider}
                />
                <div className="border-b border-line bg-canvas px-4 py-2 text-[11px] font-medium text-ink-secondary">
                  {analysis.routes.length} route{analysis.routes.length === 1 ? "" : "s"} ranked by No Travel, Severe, High miles, average risk, and ETA
                </div>
                <RouteList
                  routes={analysis.routes}
                  selectedRouteId={selectedRouteId}
                  onSelectRoute={onSelectRoute}
                  onOpenTimeline={(id) => setTimelineRouteId(id)}
                />
              </>
            )}

            {!analysis && !isLoading && (
              <div className="px-4 py-4">
                <p className="mb-2 text-xs font-medium text-ink-secondary">
                  Try a sample corridor
                </p>
                <div className="space-y-1.5">
                  {CORRIDOR_PRESETS.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => onPresetSelect(preset)}
                      className="flex w-full items-center justify-between rounded-lg border border-line bg-canvas px-3 py-2 text-left transition-colors hover:border-brand/50 hover:bg-brand-soft/50"
                    >
                      <div>
                        <p className="text-xs font-semibold text-ink">
                          {preset.name}
                        </p>
                        <p className="text-[11px] text-ink-tertiary">
                          {preset.note}
                        </p>
                      </div>
                      <span className="text-[11px] font-medium text-brand">
                        Run
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
