import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Maximize2 } from "lucide-react";
import {
  prepareHeatmapBuffers,
  renderHeatmapPixels,
} from "../lib/heatmapCanvas";
import { RISK_META } from "../lib/risk";
import type {
  AnalyzeResponse,
  Checkpoint,
  HeatmapLayerMode,
  LocationPoint,
} from "../types/api";
import { buildCheckpointPopupHtml } from "./CheckpointPopover";
import { ForecastScrubber } from "./ForecastScrubber";
import { LayerControl } from "./LayerControl";

const BASEMAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";
const HEATMAP_W = 280;
const HEATMAP_H = 180;

interface RouteMapProps {
  analysis: AnalyzeResponse | null;
  origin: LocationPoint | null;
  destination: LocationPoint | null;
  selectedRouteId: string | null;
  focusCheckpoint: Checkpoint | null;
  forecastHour: number;
  isPlaying: boolean;
  layerMode: HeatmapLayerMode;
  layerOpacity: number;
  onSelectRoute: (routeId: string) => void;
  onSelectCheckpointIndex: (index: number | null) => void;
  onForecastHourChange: (hour: number) => void;
  onTogglePlay: () => void;
  onLayerModeChange: (mode: HeatmapLayerMode) => void;
  onLayerOpacityChange: (val: number) => void;
}

function interpolateTruckPosition(
  route: AnalyzeResponse["routes"][number] | undefined,
  hoursFromDeparture: number,
): [number, number] | null {
  if (!route || route.checkpoints.length === 0) return null;
  const cps = route.checkpoints;
  if (hoursFromDeparture <= cps[0].hours_from_departure) {
    return [cps[0].lon, cps[0].lat];
  }
  const last = cps[cps.length - 1];
  if (hoursFromDeparture >= last.hours_from_departure) {
    return [last.lon, last.lat];
  }
  for (let i = 0; i < cps.length - 1; i++) {
    const a = cps[i];
    const b = cps[i + 1];
    if (
      hoursFromDeparture >= a.hours_from_departure &&
      hoursFromDeparture <= b.hours_from_departure
    ) {
      const span = Math.max(1e-6, b.hours_from_departure - a.hours_from_departure);
      const t = (hoursFromDeparture - a.hours_from_departure) / span;
      return [a.lon + (b.lon - a.lon) * t, a.lat + (b.lat - a.lat) * t];
    }
  }
  return [last.lon, last.lat];
}

function createPinElement(color: string, label: string): HTMLDivElement {
  const el = document.createElement("div");
  el.style.width = "16px";
  el.style.height = "16px";
  el.style.borderRadius = "9999px";
  el.style.backgroundColor = color;
  el.style.border = "3px solid #ffffff";
  el.style.boxShadow = "0 2px 8px rgba(20,32,46,0.35)";
  el.setAttribute("aria-label", label);
  return el;
}

function createTruckElement(): HTMLDivElement {
  const el = document.createElement("div");
  el.style.width = "24px";
  el.style.height = "24px";
  el.style.borderRadius = "9999px";
  el.style.backgroundColor = "#0f4c81";
  el.style.border = "2.5px solid #ffffff";
  el.style.boxShadow = "0 2px 10px rgba(15,76,129,0.5)";
  el.style.display = "flex";
  el.style.alignItems = "center";
  el.style.justifyContent = "center";
  el.innerHTML =
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg>';
  return el;
}

export function RouteMap({
  analysis,
  origin,
  destination,
  selectedRouteId,
  focusCheckpoint,
  forecastHour,
  isPlaying,
  layerMode,
  layerOpacity,
  onSelectRoute,
  onSelectCheckpointIndex,
  onForecastHourChange,
  onTogglePlay,
  onLayerModeChange,
  onLayerOpacityChange,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const originMarkerRef = useRef<maplibregl.Marker | null>(null);
  const destMarkerRef = useRef<maplibregl.Marker | null>(null);
  const truckMarkerRef = useRef<maplibregl.Marker | null>(null);
  const heatmapCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const heatmapImageDataRef = useRef<ImageData | null>(null);
  const mapReadyRef = useRef(false);
  const [mapReady, setMapReady] = useState(false);
  const [trackTruck, setTrackTruck] = useState(true);

  // Keep latest callbacks in refs for MapLibre event handlers
  const analysisRef = useRef(analysis);
  const selectedRouteIdRef = useRef(selectedRouteId);
  const onSelectRouteRef = useRef(onSelectRoute);
  const onSelectCheckpointIndexRef = useRef(onSelectCheckpointIndex);
  analysisRef.current = analysis;
  selectedRouteIdRef.current = selectedRouteId;
  onSelectRouteRef.current = onSelectRoute;
  onSelectCheckpointIndexRef.current = onSelectCheckpointIndex;

  // Flatten heatmap grid once per analysis response into Float32Arrays
  const heatmapBuffers = useMemo(() => {
    if (!analysis) return null;
    return prepareHeatmapBuffers(
      analysis.heatmap,
      analysis.request_meta.load_weight_lbs,
    );
  }, [analysis]);

  const selectedRoute = useMemo(() => {
    if (!analysis) return undefined;
    return (
      analysis.routes.find((r) => r.id === selectedRouteId) ??
      analysis.routes[0]
    );
  }, [analysis, selectedRouteId]);

  const fitAllRoutes = () => {
    const map = mapRef.current;
    if (!map) return;
    if (analysis && analysis.routes.length > 0) {
      const bounds = new maplibregl.LngLatBounds();
      for (const r of analysis.routes) {
        for (const coord of r.geometry.coordinates) {
          bounds.extend(coord);
        }
      }
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, {
          padding: { top: 80, right: 80, bottom: 130, left: 60 },
          duration: 500,
          maxZoom: 11,
        });
      }
    } else if (origin && destination) {
      const bounds = new maplibregl.LngLatBounds();
      bounds.extend([origin.lon, origin.lat]);
      bounds.extend([destination.lon, destination.lat]);
      map.fitBounds(bounds, { padding: 80, duration: 500, maxZoom: 10 });
    }
  };

  // Initialize MapLibre once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLE,
      center: [-96.5, 39.2],
      zoom: 3.8,
      attributionControl: { compact: true },
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");

    const canvas = document.createElement("canvas");
    canvas.width = HEATMAP_W;
    canvas.height = HEATMAP_H;
    heatmapCanvasRef.current = canvas;
    const initCtx = canvas.getContext("2d");
    heatmapImageDataRef.current = initCtx
      ? initCtx.createImageData(HEATMAP_W, HEATMAP_H)
      : null;

    map.on("load", () => {
      // Inactive route overview layer
      map.addSource("routes-inactive", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "routes-inactive-line",
        type: "line",
        source: "routes-inactive",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#64748b",
          "line-width": 3.5,
          "line-opacity": 0.58,
        },
      });

      // Active route casing & risk-colored segments
      map.addSource("route-active-segments", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "route-active-casing",
        type: "line",
        source: "route-active-segments",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": 9,
          "line-opacity": 0.94,
        },
      });
      map.addLayer({
        id: "route-active-risk",
        type: "line",
        source: "route-active-segments",
        filter: ["!=", ["get", "risk"], "no_travel"],
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": ["get", "color"],
          "line-width": 5.5,
        },
      });
      // Distinct dashed pattern for No Travel (colorblind-safe separation from Severe red)
      map.addLayer({
        id: "route-active-no-travel",
        type: "line",
        source: "route-active-segments",
        filter: ["==", ["get", "risk"], "no_travel"],
        layout: { "line-join": "round", "line-cap": "butt" },
        paint: {
          "line-color": RISK_META.no_travel.color,
          "line-width": 6,
          "line-dasharray": [2.2, 1.4],
        },
      });

      // Checkpoints source & circle layer
      map.addSource("route-checkpoints", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "route-checkpoints-circle",
        type: "circle",
        source: "route-checkpoints",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            4,
            ["case", [">=", ["get", "score"], 2], 5.5, 4],
            8,
            ["case", [">=", ["get", "score"], 2], 7.5, 5.5],
          ],
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.8,
        },
      });

      // Click inactive route to promote it
      map.on("click", "routes-inactive-line", (e) => {
        const rid = e.features?.[0]?.properties?.routeId;
        if (typeof rid === "string") {
          onSelectRouteRef.current(rid);
        }
      });
      map.on("mouseenter", "routes-inactive-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-inactive-line", () => {
        map.getCanvas().style.cursor = "";
      });

      // Checkpoint click -> crisp native popup
      map.on("click", "route-checkpoints-circle", (e) => {
        const feat = e.features?.[0];
        const idx = feat?.properties?.index;
        const currAnalysis = analysisRef.current;
        const activeRoute =
          currAnalysis?.routes.find((r) => r.id === selectedRouteIdRef.current) ??
          currAnalysis?.routes[0];
        if (!activeRoute || typeof idx !== "number") return;
        const cp = activeRoute.checkpoints[idx];
        if (!cp) return;
        onSelectCheckpointIndexRef.current(cp.index);
        popupRef.current?.remove();
        popupRef.current = new maplibregl.Popup({ offset: 12, maxWidth: "280px" })
          .setLngLat([cp.lon, cp.lat])
          .setHTML(buildCheckpointPopupHtml(cp, activeRoute.label))
          .addTo(map);
      });
      map.on("mouseenter", "route-checkpoints-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "route-checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });

      mapReadyRef.current = true;
      setMapReady(true);
    });

    mapRef.current = map;

    return () => {
      popupRef.current?.remove();
      originMarkerRef.current?.remove();
      destMarkerRef.current?.remove();
      truckMarkerRef.current?.remove();
      map.remove();
      mapRef.current = null;
      mapReadyRef.current = false;
    };
  }, []);

  // Sync Origin/Destination pins
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (origin) {
      if (!originMarkerRef.current) {
        originMarkerRef.current = new maplibregl.Marker({
          element: createPinElement("#0f4c81", "Origin"),
        })
          .setLngLat([origin.lon, origin.lat])
          .addTo(map);
      } else {
        originMarkerRef.current.setLngLat([origin.lon, origin.lat]);
      }
    } else {
      originMarkerRef.current?.remove();
      originMarkerRef.current = null;
    }

    if (destination) {
      if (!destMarkerRef.current) {
        destMarkerRef.current = new maplibregl.Marker({
          element: createPinElement("#dc2626", "Destination"),
        })
          .setLngLat([destination.lon, destination.lat])
          .addTo(map);
      } else {
        destMarkerRef.current.setLngLat([destination.lon, destination.lat]);
      }
    } else {
      destMarkerRef.current?.remove();
      destMarkerRef.current = null;
    }
  }, [origin, destination, mapReady]);

  // Sync GeoJSON route sources & fit bounds when new analysis arrives
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReadyRef.current) return;

    const inactiveSrc = map.getSource("routes-inactive") as maplibregl.GeoJSONSource | undefined;
    const activeSrc = map.getSource("route-active-segments") as maplibregl.GeoJSONSource | undefined;
    const cpSrc = map.getSource("route-checkpoints") as maplibregl.GeoJSONSource | undefined;
    if (!inactiveSrc || !activeSrc || !cpSrc) return;

    if (!analysis || !selectedRoute) {
      inactiveSrc.setData({ type: "FeatureCollection", features: [] });
      activeSrc.setData({ type: "FeatureCollection", features: [] });
      cpSrc.setData({ type: "FeatureCollection", features: [] });
      popupRef.current?.remove();
      return;
    }

    inactiveSrc.setData({
      type: "FeatureCollection",
      features: analysis.routes
        .filter((r) => r.id !== selectedRoute.id)
        .map((r) => ({
          type: "Feature",
          properties: { routeId: r.id },
          geometry: r.geometry,
        })),
    });

    activeSrc.setData({
      type: "FeatureCollection",
      features: selectedRoute.segments.map((seg) => ({
        type: "Feature",
        properties: {
          risk: seg.risk,
          color: RISK_META[seg.risk].barColor,
        },
        geometry: {
          type: "LineString",
          coordinates: seg.coordinates,
        },
      })),
    });

    cpSrc.setData({
      type: "FeatureCollection",
      features: selectedRoute.checkpoints.map((cp) => {
        const level = cp.risk?.level ?? "low";
        return {
          type: "Feature",
          properties: {
            index: cp.index,
            score: cp.risk?.score ?? 0,
            color: RISK_META[level].barColor,
          },
          geometry: {
            type: "Point",
            coordinates: [cp.lon, cp.lat],
          },
        };
      }),
    });
  }, [analysis, selectedRoute, mapReady]);

  // Fit bounds when analysis changes
  useEffect(() => {
    if (!mapReady || !analysis) return;
    fitAllRoutes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis, mapReady]);

  // Mount/reposition heatmap CanvasSource underneath route lines when analysis changes
  useEffect(() => {
    const map = mapRef.current;
    const canvas = heatmapCanvasRef.current;
    if (!map || !mapReadyRef.current || !canvas) return;

    if (map.getLayer("weather-heatmap-layer")) {
      map.removeLayer("weather-heatmap-layer");
    }
    if (map.getSource("weather-heatmap")) {
      map.removeSource("weather-heatmap");
    }
    if (!heatmapBuffers) return;

    const [minLon, minLat, maxLon, maxLat] = heatmapBuffers.bbox;
    map.addSource("weather-heatmap", {
      type: "canvas",
      canvas,
      animate: false,
      coordinates: [
        [minLon, maxLat],
        [maxLon, maxLat],
        [maxLon, minLat],
        [minLon, minLat],
      ],
    });
    map.addLayer(
      {
        id: "weather-heatmap-layer",
        type: "raster",
        source: "weather-heatmap",
        paint: {
          "raster-opacity": layerMode === "off" ? 0 : layerOpacity,
          "raster-fade-duration": 0,
          "raster-resampling": "linear",
        },
      },
      "routes-inactive-line",
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [heatmapBuffers, mapReady]);

  // Update raster opacity without rebuilding layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReadyRef.current || !map.getLayer("weather-heatmap-layer")) return;
    map.setPaintProperty(
      "weather-heatmap-layer",
      "raster-opacity",
      layerMode === "off" ? 0 : layerOpacity,
    );
  }, [layerMode, layerOpacity, mapReady]);

  // 60fps imperative canvas repaint on forecast hour / layer mode change
  useEffect(() => {
    const map = mapRef.current;
    const canvas = heatmapCanvasRef.current;
    const imgData = heatmapImageDataRef.current;
    if (!map || !mapReadyRef.current || !canvas || !imgData || !heatmapBuffers) return;
    if (layerMode === "off") return;

    const rafId = requestAnimationFrame(() => {
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      renderHeatmapPixels(
        heatmapBuffers,
        forecastHour,
        layerMode,
        HEATMAP_W,
        HEATMAP_H,
        imgData.data,
      );
      ctx.putImageData(imgData, 0, 0);

      const src = map.getSource("weather-heatmap") as maplibregl.CanvasSource | undefined;
      if (src) {
        src.play();
        map.once("render", () => src.pause());
        map.triggerRepaint();
      }
    });

    return () => cancelAnimationFrame(rafId);
  }, [heatmapBuffers, forecastHour, layerMode, mapReady]);

  // Update truck position marker for +Xh
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReadyRef.current) return;

    if (!analysis || !selectedRoute || !trackTruck) {
      truckMarkerRef.current?.remove();
      truckMarkerRef.current = null;
      return;
    }
    const pos = interpolateTruckPosition(selectedRoute, forecastHour);
    if (!pos) return;
    if (!truckMarkerRef.current) {
      truckMarkerRef.current = new maplibregl.Marker({
        element: createTruckElement(),
      })
        .setLngLat(pos)
        .addTo(map);
    } else {
      truckMarkerRef.current.setLngLat(pos);
    }
  }, [analysis, selectedRoute, forecastHour, trackTruck, mapReady]);

  // Fly to focused checkpoint clicked from timeline
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusCheckpoint || !selectedRoute) return;
    map.easeTo({
      center: [focusCheckpoint.lon, focusCheckpoint.lat],
      zoom: Math.max(map.getZoom(), 7.5),
      duration: 450,
    });
    popupRef.current?.remove();
    popupRef.current = new maplibregl.Popup({ offset: 12, maxWidth: "280px" })
      .setLngLat([focusCheckpoint.lon, focusCheckpoint.lat])
      .setHTML(buildCheckpointPopupHtml(focusCheckpoint, selectedRoute.label))
      .addTo(map);
  }, [focusCheckpoint, selectedRoute]);

  return (
    <div className="relative h-full w-full flex-1 overflow-hidden bg-[#e8edf2]">
      <div ref={containerRef} className="h-full w-full" aria-label="Interactive route and weather map" />

      {/* Top-right layer controls & legend */}
      <div className="pointer-events-none absolute right-3 top-3 z-20 flex flex-col items-end gap-2">
        <LayerControl
          mode={layerMode}
          opacity={layerOpacity}
          hasHeatmap={Boolean(analysis)}
          onModeChange={onLayerModeChange}
          onOpacityChange={onLayerOpacityChange}
        />
        {analysis && (
          <button
            type="button"
            onClick={fitAllRoutes}
            title="Fit all routes in view"
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface/95 px-2.5 py-1.5 text-[11px] font-medium text-ink shadow-sm hover:bg-canvas"
          >
            <Maximize2 className="h-3.5 w-3.5 text-ink-secondary" />
            Fit routes
          </button>
        )}
      </div>

      {/* Bottom-center 0-48h forecast scrubber */}
      {analysis && (
        <div className="pointer-events-none absolute bottom-16 left-3 right-3 z-20 flex justify-center md:bottom-5">
          <ForecastScrubber
            timestamps={analysis.heatmap.timestamps}
            peakRisks={analysis.heatmap.hourly_corridor_peak_risk}
            hour={forecastHour}
            isPlaying={isPlaying}
            trackTruck={trackTruck}
            onHourChange={onForecastHourChange}
            onTogglePlay={onTogglePlay}
            onToggleTrackTruck={() => setTrackTruck((prev) => !prev)}
          />
        </div>
      )}

      {/* Subtle empty map hint before first analysis */}
      {!analysis && (
        <div className="pointer-events-none absolute bottom-20 left-1/2 z-10 hidden -translate-x-1/2 rounded-full border border-line bg-surface/90 px-4 py-1.5 text-xs text-ink-secondary shadow-sm backdrop-blur-sm md:block">
          Enter an origin and destination or pick a sample corridor to compare 3 routes
        </div>
      )}
    </div>
  );
}
