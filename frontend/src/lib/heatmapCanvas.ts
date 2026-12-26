import type { HeatmapData, HeatmapLayerMode } from "../types/api";
import { continuousRiskValue } from "./risk";

type RGBA = [number, number, number, number];
interface ColorStop {
  val: number;
  rgba: RGBA;
}

const RISK_STOPS: ColorStop[] = [
  { val: 0.0, rgba: [22, 163, 74, 24] }, // subtle calm green tint
  { val: 0.7, rgba: [34, 197, 94, 55] },
  { val: 1.0, rgba: [245, 158, 11, 130] }, // moderate amber
  { val: 2.0, rgba: [234, 88, 12, 175] }, // high orange
  { val: 3.0, rgba: [220, 38, 38, 205] }, // severe red
  { val: 4.0, rgba: [107, 33, 168, 230] }, // no travel violet
];

const WIND_STOPS: ColorStop[] = [
  { val: 0, rgba: [219, 234, 254, 10] },
  { val: 15, rgba: [96, 165, 250, 70] },
  { val: 25, rgba: [20, 184, 166, 135] },
  { val: 35, rgba: [245, 158, 11, 180] },
  { val: 45, rgba: [220, 38, 38, 210] },
  { val: 55, rgba: [107, 33, 168, 235] },
];

const RAIN_STOPS: ColorStop[] = [
  { val: 0.0, rgba: [14, 165, 233, 0] },
  { val: 0.03, rgba: [56, 189, 248, 70] },
  { val: 0.1, rgba: [14, 165, 233, 135] },
  { val: 0.25, rgba: [37, 99, 235, 180] },
  { val: 0.5, rgba: [220, 38, 38, 205] },
  { val: 1.0, rgba: [107, 33, 168, 230] },
];

const SNOW_STOPS: ColorStop[] = [
  { val: 0.0, rgba: [147, 197, 253, 0] },
  { val: 0.1, rgba: [186, 230, 253, 85] },
  { val: 0.5, rgba: [96, 165, 250, 150] },
  { val: 1.0, rgba: [79, 70, 229, 185] },
  { val: 2.0, rgba: [126, 34, 206, 210] },
  { val: 3.0, rgba: [88, 28, 135, 235] },
];

export const LAYER_LEGENDS: Record<
  Exclude<HeatmapLayerMode, "off">,
  { title: string; unit: string; gradientCss: string; ticks: string[] }
> = {
  risk: {
    title: "Weather risk",
    unit: "score",
    gradientCss:
      "linear-gradient(to right, rgba(22,163,74,0.45) 0%, #f59e0b 28%, #ea580c 52%, #dc2626 76%, #6b21a8 100%)",
    ticks: ["Low", "Mod", "High", "Sev", "NT"],
  },
  wind: {
    title: "Sustained wind",
    unit: "mph",
    gradientCss:
      "linear-gradient(to right, rgba(96,165,250,0.25) 0%, #14b8a6 45%, #f59e0b 64%, #dc2626 82%, #6b21a8 100%)",
    ticks: ["0", "25", "35", "45", "55+"],
  },
  rain: {
    title: "Rainfall rate",
    unit: "in/hr",
    gradientCss:
      "linear-gradient(to right, rgba(56,189,248,0.15) 0%, #0ea5e9 15%, #2563eb 35%, #dc2626 65%, #6b21a8 100%)",
    ticks: ["0", "0.10", "0.25", "0.50", "1.0+"],
  },
  snow: {
    title: "Snowfall rate",
    unit: "in/hr",
    gradientCss:
      "linear-gradient(to right, rgba(186,230,253,0.15) 0%, #60a5fa 20%, #4f46e5 40%, #7e22ce 72%, #581c87 100%)",
    ticks: ["0", "0.5", "1.0", "2.0", "3.0+"],
  },
};

function sampleStops(val: number, stops: ColorStop[]): RGBA {
  if (val <= stops[0].val) return stops[0].rgba;
  const last = stops[stops.length - 1];
  if (val >= last.val) return last.rgba;
  for (let i = 0; i < stops.length - 1; i++) {
    const a = stops[i];
    const b = stops[i + 1];
    if (val >= a.val && val <= b.val) {
      const t = (val - a.val) / (b.val - a.val);
      return [
        Math.round(a.rgba[0] + (b.rgba[0] - a.rgba[0]) * t),
        Math.round(a.rgba[1] + (b.rgba[1] - a.rgba[1]) * t),
        Math.round(a.rgba[2] + (b.rgba[2] - a.rgba[2]) * t),
        Math.round(a.rgba[3] + (b.rgba[3] - a.rgba[3]) * t),
      ];
    }
  }
  return last.rgba;
}

function latToMercY(latDeg: number): number {
  const rad = (Math.max(-85, Math.min(85, latDeg)) * Math.PI) / 180;
  return Math.log(Math.tan(Math.PI / 4 + rad / 2));
}

function mercYToLat(y: number): number {
  return ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI;
}

export interface PreparedHeatmapBuffers {
  rows: number;
  cols: number;
  hours: number;
  bbox: [number, number, number, number];
  corridorWeights: Float32Array;
  wind: Float32Array; // [hour * cells + cell]
  rain: Float32Array;
  snow: Float32Array;
  risk: Float32Array;
}

/**
 * Flatten JSON heatmap matrices once into contiguous Float32Arrays for <2ms frame renders.
 */
export function prepareHeatmapBuffers(
  heatmap: HeatmapData,
  loadWeightLbs: number,
): PreparedHeatmapBuffers {
  const { rows, cols, bbox } = heatmap;
  const cells = rows * cols;
  const hours = heatmap.timestamps.length;

  const corridorWeights = new Float32Array(cells);
  for (let i = 0; i < cells; i++) {
    corridorWeights[i] = heatmap.corridor_weights[i] ?? 1.0;
  }

  const wind = new Float32Array(hours * cells);
  const rain = new Float32Array(hours * cells);
  const snow = new Float32Array(hours * cells);
  const risk = new Float32Array(hours * cells);

  for (let c = 0; c < cells; c++) {
    const wArr = heatmap.wind_mph[c];
    const rArr = heatmap.rain_in_hr[c];
    const sArr = heatmap.snow_in_hr[c];
    for (let h = 0; h < hours; h++) {
      const idx = h * cells + c;
      const wv = wArr ? wArr[h] ?? 0 : 0;
      const rv = rArr ? rArr[h] ?? 0 : 0;
      const sv = sArr ? sArr[h] ?? 0 : 0;
      wind[idx] = wv;
      rain[idx] = rv;
      snow[idx] = sv;
      risk[idx] = continuousRiskValue(wv, rv, sv, loadWeightLbs);
    }
  }

  return { rows, cols, hours, bbox, corridorWeights, wind, rain, snow, risk };
}

/**
 * Render one forecast hour frame into an RGBA Uint8ClampedArray using Web Mercator-aligned
 * bilinear interpolation and smooth corridor feathering.
 */
export function renderHeatmapPixels(
  buffers: PreparedHeatmapBuffers,
  hourIndex: number,
  mode: Exclude<HeatmapLayerMode, "off">,
  width: number,
  height: number,
  outPixels?: Uint8ClampedArray,
): Uint8ClampedArray {
  const pixels = outPixels ?? new Uint8ClampedArray(width * height * 4);
  const { rows, cols, bbox, corridorWeights } = buffers;
  const cells = rows * cols;
  const safeHour = Math.max(0, Math.min(buffers.hours - 1, Math.round(hourIndex)));
  const offset = safeHour * cells;

  const field =
    mode === "wind"
      ? buffers.wind
      : mode === "rain"
        ? buffers.rain
        : mode === "snow"
          ? buffers.snow
          : buffers.risk;

  const stops =
    mode === "wind"
      ? WIND_STOPS
      : mode === "rain"
        ? RAIN_STOPS
        : mode === "snow"
          ? SNOW_STOPS
          : RISK_STOPS;

  const minLat = bbox[1];
  const maxLat = bbox[3];
  const latSpan = Math.max(1e-6, maxLat - minLat);
  const yNorth = latToMercY(maxLat);
  const ySouth = latToMercY(minLat);

  // Precompute Mercator-aligned row interpolation coordinates
  const rowIndices = new Float32Array(height);
  for (let py = 0; py < height; py++) {
    const v = height > 1 ? py / (height - 1) : 0;
    const mercY = yNorth + v * (ySouth - yNorth);
    const lat = mercYToLat(mercY);
    const rf = ((maxLat - lat) / latSpan) * (rows - 1);
    rowIndices[py] = Math.max(0, Math.min(rows - 1, rf));
  }

  for (let py = 0; py < height; py++) {
    const rf = rowIndices[py];
    const r0 = Math.floor(rf);
    const r1 = Math.min(rows - 1, r0 + 1);
    const tr = rf - r0;
    const row0Base = r0 * cols;
    const row1Base = r1 * cols;

    for (let px = 0; px < width; px++) {
      const cf = width > 1 ? (px / (width - 1)) * (cols - 1) : 0;
      const c0 = Math.floor(cf);
      const c1 = Math.min(cols - 1, c0 + 1);
      const tc = cf - c0;

      const i00 = row0Base + c0;
      const i01 = row0Base + c1;
      const i10 = row1Base + c0;
      const i11 = row1Base + c1;

      const w00 = corridorWeights[i00];
      const w01 = corridorWeights[i01];
      const w10 = corridorWeights[i10];
      const w11 = corridorWeights[i11];
      const wtTop = w00 + (w01 - w00) * tc;
      const wtBot = w10 + (w11 - w10) * tc;
      const weight = wtTop + (wtBot - wtTop) * tr;

      const outIdx = (py * width + px) * 4;
      if (weight <= 0.01) {
        pixels[outIdx] = 0;
        pixels[outIdx + 1] = 0;
        pixels[outIdx + 2] = 0;
        pixels[outIdx + 3] = 0;
        continue;
      }

      const v00 = field[offset + i00];
      const v01 = field[offset + i01];
      const v10 = field[offset + i10];
      const v11 = field[offset + i11];
      const vTop = v00 + (v01 - v00) * tc;
      const vBot = v10 + (v11 - v10) * tc;
      const val = vTop + (vBot - vTop) * tr;

      const rgba = sampleStops(val, stops);
      pixels[outIdx] = rgba[0];
      pixels[outIdx + 1] = rgba[1];
      pixels[outIdx + 2] = rgba[2];
      pixels[outIdx + 3] = Math.round(rgba[3] * weight);
    }
  }

  return pixels;
}
