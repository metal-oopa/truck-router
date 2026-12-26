import { useCallback, useEffect, useRef, useState } from "react";
import { DispatchRail } from "./components/DispatchRail";
import { RouteMap } from "./components/RouteMap";
import { useForecastPlayer } from "./hooks/useForecastPlayer";
import { analyzeRoutes } from "./lib/api";
import { defaultDepartureLocalInput } from "./lib/format";
import {
  estimateGreatCircleMiles,
  suggestSpacingForDistance,
  type CorridorPreset,
} from "./lib/presets";
import type {
  AnalyzeResponse,
  Checkpoint,
  HeatmapLayerMode,
  LocationPoint,
  SpacingMiles,
} from "./types/api";

export function App() {
  const [origin, setOrigin] = useState<LocationPoint | null>(null);
  const [destination, setDestination] = useState<LocationPoint | null>(null);
  const [departureLocal, setDepartureLocal] = useState<string>(defaultDepartureLocalInput);
  const [loadWeightLbs, setLoadWeightLbs] = useState<number>(38000);
  const [spacingMiles, setSpacingMiles] = useState<SpacingMiles>(25);
  const [spacingTouched, setSpacingTouched] = useState(false);

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [focusCheckpoint, setFocusCheckpoint] = useState<Checkpoint | null>(null);
  const [activeCheckpointIndex, setActiveCheckpointIndex] = useState<number | null>(null);

  const [isLoading, setIsLoading] = useState(false);
  const [loadingStage, setLoadingStage] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [layerMode, setLayerMode] = useState<HeatmapLayerMode>("risk");
  const [layerOpacity, setLayerOpacity] = useState(0.62);

  const abortRef = useRef<AbortController | null>(null);
  const maxHour = Math.max(0, (analysis?.heatmap.timestamps.length ?? 49) - 1);
  const forecast = useForecastPlayer(maxHour);

  // Smart default spacing when both endpoints are picked and user hasn't overridden manually
  useEffect(() => {
    if (!origin || !destination || spacingTouched) return;
    const dist = estimateGreatCircleMiles(origin, destination);
    setSpacingMiles(suggestSpacingForDistance(dist));
  }, [origin, destination, spacingTouched]);

  const runAnalysis = useCallback(
    async (params: {
      origin: LocationPoint;
      destination: LocationPoint;
      departureLocal: string;
      loadWeightLbs: number;
      spacingMiles: SpacingMiles;
    }) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setIsLoading(true);
      setErrorMessage(null);
      setLoadingStage("Generating 3 route options...");

      const stageTimer1 = window.setTimeout(() => {
        setLoadingStage("Sampling corridor weather...");
      }, 1600);
      const stageTimer2 = window.setTimeout(() => {
        setLoadingStage("Waking server & fetching forecast...");
      }, 4500);

      try {
        const depIso = new Date(params.departureLocal).toISOString();
        const data = await analyzeRoutes(
          {
            origin: params.origin,
            destination: params.destination,
            departure_time: depIso,
            load_weight_lbs: params.loadWeightLbs,
            spacing_miles: params.spacingMiles,
          },
          controller.signal,
        );
        setAnalysis(data);
        setSelectedRouteId(data.recommended_route_id ?? data.routes[0]?.id ?? null);
        setFocusCheckpoint(null);
        setActiveCheckpointIndex(null);
        forecast.reset();
      } catch (err) {
        if (controller.signal.aborted) return;
        setErrorMessage(
          err instanceof Error ? err.message : "Failed to analyze routes.",
        );
      } finally {
        window.clearTimeout(stageTimer1);
        window.clearTimeout(stageTimer2);
        if (!controller.signal.aborted) {
          setIsLoading(false);
          setLoadingStage("");
        }
      }
    },
    [forecast],
  );

  const handleSubmit = () => {
    if (!origin || !destination || !departureLocal) return;
    void runAnalysis({
      origin,
      destination,
      departureLocal,
      loadWeightLbs,
      spacingMiles,
    });
  };

  const handleSwap = () => {
    setOrigin(destination);
    setDestination(origin);
  };

  const handlePresetSelect = (preset: CorridorPreset) => {
    setOrigin(preset.origin);
    setDestination(preset.destination);
    setLoadWeightLbs(preset.defaultWeightLbs);
    setSpacingMiles(preset.defaultSpacing);
    setSpacingTouched(true);
    void runAnalysis({
      origin: preset.origin,
      destination: preset.destination,
      departureLocal,
      loadWeightLbs: preset.defaultWeightLbs,
      spacingMiles: preset.defaultSpacing,
    });
  };

  const handleSpacingChange = (val: SpacingMiles) => {
    setSpacingTouched(true);
    setSpacingMiles(val);
    if (analysis && origin && destination) {
      void runAnalysis({
        origin,
        destination,
        departureLocal,
        loadWeightLbs,
        spacingMiles: val,
      });
    }
  };

  return (
    <main className="flex h-[100dvh] w-full flex-col overflow-hidden bg-canvas md:flex-row">
      <DispatchRail
        origin={origin}
        destination={destination}
        departureLocal={departureLocal}
        loadWeightLbs={loadWeightLbs}
        spacingMiles={spacingMiles}
        isLoading={isLoading}
        loadingStage={loadingStage}
        errorMessage={errorMessage}
        analysis={analysis}
        selectedRouteId={selectedRouteId}
        activeCheckpointIndex={activeCheckpointIndex}
        onOriginChange={setOrigin}
        onDestinationChange={setDestination}
        onSwap={handleSwap}
        onDepartureChange={setDepartureLocal}
        onLoadWeightChange={setLoadWeightLbs}
        onSpacingChange={handleSpacingChange}
        onSubmit={handleSubmit}
        onPresetSelect={handlePresetSelect}
        onSelectRoute={(id) => {
          setSelectedRouteId(id);
          setActiveCheckpointIndex(null);
          setFocusCheckpoint(null);
        }}
        onFocusCheckpoint={(cp) => {
          setActiveCheckpointIndex(cp.index);
          setFocusCheckpoint(cp);
        }}
      />

      <RouteMap
        analysis={analysis}
        origin={origin}
        destination={destination}
        selectedRouteId={selectedRouteId}
        focusCheckpoint={focusCheckpoint}
        forecastHour={forecast.hour}
        isPlaying={forecast.isPlaying}
        layerMode={layerMode}
        layerOpacity={layerOpacity}
        onSelectRoute={(id) => {
          setSelectedRouteId(id);
          setActiveCheckpointIndex(null);
        }}
        onSelectCheckpointIndex={setActiveCheckpointIndex}
        onForecastHourChange={(h) => {
          forecast.setIsPlaying(false);
          forecast.setHour(h);
        }}
        onTogglePlay={forecast.togglePlay}
        onLayerModeChange={setLayerMode}
        onLayerOpacityChange={setLayerOpacity}
      />
    </main>
  );
}

export default App;
