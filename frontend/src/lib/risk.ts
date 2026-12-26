import type { RiskLevel } from "../types/api";

export const RISK_ORDER: RiskLevel[] = [
  "low",
  "moderate",
  "high",
  "severe",
  "no_travel",
];

export const RISK_META: Record<
  RiskLevel,
  {
    label: string;
    shortLabel: string;
    score: number;
    color: string;
    barColor: string;
    bgColor: string;
    textColor: string;
  }
> = {
  low: {
    label: "Low",
    shortLabel: "Low",
    score: 0,
    color: "#15803d",
    barColor: "#16a34a",
    bgColor: "#dcfce7",
    textColor: "#166534",
  },
  moderate: {
    label: "Moderate",
    shortLabel: "Mod",
    score: 1,
    color: "#d97706",
    barColor: "#f59e0b",
    bgColor: "#fef3c7",
    textColor: "#92400e",
  },
  high: {
    label: "High",
    shortLabel: "High",
    score: 2,
    color: "#ea580c",
    barColor: "#ea580c",
    bgColor: "#ffedd5",
    textColor: "#9a3412",
  },
  severe: {
    label: "Severe",
    shortLabel: "Sev",
    score: 3,
    color: "#dc2626",
    barColor: "#dc2626",
    bgColor: "#fee2e2",
    textColor: "#991b1b",
  },
  no_travel: {
    label: "No Travel",
    shortLabel: "NT",
    score: 4,
    color: "#6b21a8",
    barColor: "#7e22ce",
    bgColor: "#f3e8ff",
    textColor: "#581c87",
  },
};

export function scoreToRiskLevel(score: number): RiskLevel {
  if (score >= 4) return "no_travel";
  if (score >= 3) return "severe";
  if (score >= 2) return "high";
  if (score >= 1) return "moderate";
  return "low";
}

export function classifyWindScore(windMph: number, loadWeightLbs: number): number {
  const w = Math.max(0, windMph);
  if (w >= 55) return 4;
  if (w >= 45) return loadWeightLbs > 30000 ? 4 : 3;
  if (w >= 35) return loadWeightLbs > 40000 ? 3 : 2;
  if (w >= 25) return 1;
  return 0;
}

export function classifyRainScore(rainInHr: number): number {
  const r = Math.max(0, rainInHr);
  if (r > 1.0) return 4;
  if (r >= 0.5) return 3;
  if (r >= 0.25) return 2;
  if (r >= 0.1) return 1;
  return 0;
}

export function classifySnowScore(snowInHr: number): number {
  const s = Math.max(0, snowInHr);
  if (s > 3.0) return 4;
  if (s >= 2.0) return 3;
  if (s >= 1.0) return 2;
  if (s >= 0.5) return 1;
  return 0;
}

/**
 * Continuous risk score in [0, 4] matching backend thresholds so the heatmap
 * transitions smoothly across storm edges instead of showing hard stair steps.
 */
export function continuousRiskValue(
  windMph: number,
  rainInHr: number,
  snowInHr: number,
  loadWeightLbs: number,
): number {
  // Wind continuous score aligned to exact thresholds + load escalation
  const w = Math.max(0, windMph);
  let ws = 0;
  if (w < 25) {
    ws = w / 25;
  } else if (w < 35) {
    ws = 1 + (w - 25) / 10;
  } else if (w < 45) {
    ws = loadWeightLbs > 40000 ? 3 + (w - 35) / 10 : 2 + (w - 35) / 10;
  } else if (w < 55) {
    ws = loadWeightLbs > 30000 ? 4 : 3 + (w - 45) / 10;
  } else {
    ws = 4;
  }

  // Rain continuous score
  const r = Math.max(0, rainInHr);
  let rs = 0;
  if (r < 0.1) {
    rs = r / 0.1;
  } else if (r < 0.25) {
    rs = 1 + (r - 0.1) / 0.15;
  } else if (r < 0.5) {
    rs = 2 + (r - 0.25) / 0.25;
  } else if (r <= 1.0) {
    rs = 3 + (r - 0.5) / 0.5;
  } else {
    rs = 4;
  }

  // Snow continuous score
  const s = Math.max(0, snowInHr);
  let ss = 0;
  if (s < 0.5) {
    ss = s / 0.5;
  } else if (s < 1.0) {
    ss = 1 + (s - 0.5) / 0.5;
  } else if (s < 2.0) {
    ss = 2 + (s - 1.0) / 1.0;
  } else if (s <= 3.0) {
    ss = 3 + (s - 2.0) / 1.0;
  } else {
    ss = 4;
  }

  return Math.min(4, Math.max(ws, rs, ss));
}

export function discreteRiskScore(
  windMph: number,
  rainInHr: number,
  snowInHr: number,
  loadWeightLbs: number,
): number {
  return Math.max(
    classifyWindScore(windMph, loadWeightLbs),
    classifyRainScore(rainInHr),
    classifySnowScore(snowInHr),
  );
}
