import { describe, expect, it } from "vitest";
import {
  classifyRainScore,
  classifySnowScore,
  classifyWindScore,
  continuousRiskValue,
  discreteRiskScore,
} from "./risk";
import { prepareHeatmapBuffers, renderHeatmapPixels } from "./heatmapCanvas";
import type { HeatmapData } from "../types/api";

describe("client risk helpers", () => {
  it("matches backend wind and load escalation thresholds", () => {
    expect(classifyWindScore(24.9, 80000)).toBe(0);
    expect(classifyWindScore(25.0, 10000)).toBe(1);
    expect(classifyWindScore(35.0, 40000)).toBe(2);
    expect(classifyWindScore(35.0, 40001)).toBe(3);
    expect(classifyWindScore(45.0, 30000)).toBe(3);
    expect(classifyWindScore(45.0, 30001)).toBe(4);
    expect(classifyWindScore(55.0, 0)).toBe(4);
  });

  it("matches backend rain and snow thresholds", () => {
    expect(classifyRainScore(0.09)).toBe(0);
    expect(classifyRainScore(0.1)).toBe(1);
    expect(classifyRainScore(0.25)).toBe(2);
    expect(classifyRainScore(1.0)).toBe(3);
    expect(classifyRainScore(1.01)).toBe(4);

    expect(classifySnowScore(0.49)).toBe(0);
    expect(classifySnowScore(0.5)).toBe(1);
    expect(classifySnowScore(1.0)).toBe(2);
    expect(classifySnowScore(3.0)).toBe(3);
    expect(classifySnowScore(3.01)).toBe(4);
  });

  it("computes discrete and continuous combined risk consistently", () => {
    expect(discreteRiskScore(38, 0, 0, 42000)).toBe(3);
    expect(continuousRiskValue(38, 0, 0, 42000)).toBeGreaterThanOrEqual(3);
    expect(continuousRiskValue(60, 0, 0, 0)).toBe(4);
  });
});

describe("heatmap canvas renderer", () => {
  it("renders non-empty corridor pixels and transparent masked pixels", () => {
    const data: HeatmapData = {
      bbox: [-100, 38, -90, 42],
      rows: 2,
      cols: 2,
      timestamps: ["2026-12-27T08:00:00Z", "2026-12-27T09:00:00Z"],
      corridor_weights: [1, 0, 1, 0],
      points: [
        { lat: 42, lon: -100 },
        { lat: 42, lon: -90 },
        { lat: 38, lon: -100 },
        { lat: 38, lon: -90 },
      ],
      wind_mph: [
        [40, 50],
        [10, 10],
        [30, 45],
        [10, 10],
      ],
      rain_in_hr: [
        [0, 0],
        [0, 0],
        [0, 0],
        [0, 0],
      ],
      snow_in_hr: [
        [0, 0],
        [0, 0],
        [0, 0],
        [0, 0],
      ],
      hourly_corridor_peak_risk: [2, 3],
    };

    const buffers = prepareHeatmapBuffers(data, 45000);
    const px = renderHeatmapPixels(buffers, 1, "wind", 20, 10);
    expect(px.length).toBe(20 * 10 * 4);
    // West side (col 0, weight=1) has visible alpha
    expect(px[3]).toBeGreaterThan(100);
    // East edge (col 19, weight=0) is transparent
    expect(px[19 * 4 + 3]).toBe(0);
  });
});
