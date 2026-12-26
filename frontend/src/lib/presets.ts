import type { LocationPoint, SpacingMiles } from "../types/api";

export interface CorridorPreset {
  id: string;
  name: string;
  note: string;
  origin: LocationPoint;
  destination: LocationPoint;
  defaultWeightLbs: number;
  defaultSpacing: SpacingMiles;
}

export const CORRIDOR_PRESETS: CorridorPreset[] = [
  {
    id: "chi-den",
    name: "Chicago → Denver",
    note: "Plains crosswind corridor (~1,000 mi)",
    origin: { lat: 41.8781, lon: -87.6298, label: "Chicago, Illinois, United States" },
    destination: { lat: 39.7392, lon: -104.9903, label: "Denver, Colorado, United States" },
    defaultWeightLbs: 42000,
    defaultSpacing: 50,
  },
  {
    id: "sea-slc",
    name: "Seattle → Salt Lake City",
    note: "Mountain pass snow corridor (~840 mi)",
    origin: { lat: 47.6062, lon: -122.3321, label: "Seattle, Washington, United States" },
    destination: { lat: 40.7608, lon: -111.891, label: "Salt Lake City, Utah, United States" },
    defaultWeightLbs: 36000,
    defaultSpacing: 50,
  },
  {
    id: "dal-atl",
    name: "Dallas → Atlanta",
    note: "Southern storm belt (~780 mi)",
    origin: { lat: 32.7767, lon: -96.797, label: "Dallas, Texas, United States" },
    destination: { lat: 33.749, lon: -84.388, label: "Atlanta, Georgia, United States" },
    defaultWeightLbs: 32000,
    defaultSpacing: 50,
  },
];

export const WEIGHT_PRESETS = [
  { label: "Light · 15k", value: 15000 },
  { label: "Mid · 35k", value: 35000 },
  { label: "Heavy · 45k", value: 45000 },
];

export function suggestSpacingForDistance(straightLineMiles: number): SpacingMiles {
  if (straightLineMiles < 150) return 10;
  if (straightLineMiles < 500) return 25;
  return 50;
}

export function estimateGreatCircleMiles(
  a: { lat: number; lon: number },
  b: { lat: number; lon: number },
): number {
  const toRad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * toRad;
  const dLon = (b.lon - a.lon) * toRad;
  const s1 = Math.sin(dLat / 2);
  const s2 = Math.sin(dLon / 2);
  const h =
    s1 * s1 +
    Math.cos(a.lat * toRad) * Math.cos(b.lat * toRad) * s2 * s2;
  return 2 * 3958.7613 * Math.asin(Math.sqrt(Math.min(1, Math.max(0, h))));
}
