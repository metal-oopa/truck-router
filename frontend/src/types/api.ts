export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export type SpacingMiles = 10 | 25 | 50;

export type HeatmapLayerMode = "risk" | "wind" | "rain" | "snow" | "off";

export interface LocationPoint {
  lat: number;
  lon: number;
  label: string;
}

export interface GeocodeResult {
  label: string;
  lat: number;
  lon: number;
  city: string;
  state: string;
  country: string;
}

export interface WeatherSample {
  wind_mph: number;
  gust_mph: number;
  wind_dir_deg: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temp_f: number;
}

export interface RiskAssessment {
  level: RiskLevel;
  score: number;
  wind_level: RiskLevel;
  wind_base_level: RiskLevel;
  rain_level: RiskLevel;
  snow_level: RiskLevel;
  load_override_reason: string | null;
  dominant_hazard: "wind" | "rain" | "snow";
}

export interface Checkpoint {
  index: number;
  milepost: number;
  segment_miles: number;
  lat: number;
  lon: number;
  eta: string;
  hours_from_departure: number;
  weather: WeatherSample | null;
  risk: RiskAssessment | null;
}

export interface RouteSegment {
  start_mile: number;
  end_mile: number;
  risk: RiskLevel;
  coordinates: [number, number][]; // [lon, lat]
}

export interface RouteSummary {
  miles_by_risk: Record<RiskLevel, number>;
  avg_risk_score: number;
  max_risk: RiskLevel;
  max_wind_mph: number;
  max_gust_mph: number;
  max_rain_in_hr: number;
  max_snow_in_hr: number;
  load_escalations_count: number;
  recommendation_reason: string;
}

export interface EvaluatedRoute {
  id: string;
  rank: number;
  is_recommended: boolean;
  label: string;
  source: "native_primary" | "native_alternative" | "waypoint_detour";
  via_summary: string;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  distance_miles: number;
  duration_seconds: number;
  eta_arrival_time: string;
  summary: RouteSummary;
  segments: RouteSegment[];
  checkpoints: Checkpoint[];
}

export interface HeatmapData {
  bbox: [number, number, number, number]; // [min_lon, min_lat, max_lon, max_lat]
  rows: number;
  cols: number;
  timestamps: string[];
  corridor_weights: number[];
  points: { lat: number; lon: number }[];
  wind_mph: number[][]; // [cellIndex][hourIndex]
  rain_in_hr: number[][];
  snow_in_hr: number[][];
  hourly_corridor_peak_risk: number[];
}

export interface AnalyzeResponse {
  request_meta: {
    spacing_miles: SpacingMiles;
    load_weight_lbs: number;
    departure_time: string;
    routing_provider: string;
    weather_provider: string;
    fallback_routes_used: boolean;
    all_routes_no_travel: boolean;
    route_count: number;
    horizon_hours: number;
    generated_at: string;
  };
  recommended_route_id: string | null;
  routes: EvaluatedRoute[];
  heatmap: HeatmapData;
}

export interface AnalyzeRequestPayload {
  origin: LocationPoint;
  destination: LocationPoint;
  departure_time: string;
  load_weight_lbs: number;
  spacing_miles: SpacingMiles;
}
