import { formatCompass, formatShortDateTime } from "../lib/format";
import { RISK_META } from "../lib/risk";
import type { Checkpoint } from "../types/api";

/**
 * Generates crisp HTML for a MapLibre checkpoint popup so hover/click stays native and fast.
 */
export function buildCheckpointPopupHtml(cp: Checkpoint, routeLabel: string): string {
  const risk = cp.risk;
  const wx = cp.weather;
  const level = risk?.level ?? "low";
  const meta = RISK_META[level];

  const escapeHtml = (s: string) =>
    s
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const overrideBanner = risk?.load_override_reason
    ? `<div style="margin-top:8px;padding:6px 8px;border-radius:6px;background:#fee2e2;color:#991b1b;font-size:11px;line-height:1.35;font-weight:500;">${escapeHtml(risk.load_override_reason)}</div>`
    : "";

  const weatherRows = wx
    ? `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;margin-top:8px;font-size:11.5px;color:#14202e;font-variant-numeric:tabular-nums;">
        <div>
          <span style="color:#6e7d8f;display:block;font-size:10px;">Wind (${formatCompass(wx.wind_dir_deg)})</span>
          <strong>${wx.wind_mph.toFixed(1)} mph</strong> <span style="color:#6e7d8f;">(gust ${wx.gust_mph.toFixed(0)})</span>
        </div>
        <div>
          <span style="color:#6e7d8f;display:block;font-size:10px;">Temperature</span>
          <strong>${wx.temp_f.toFixed(0)} °F</strong>
        </div>
        <div>
          <span style="color:#6e7d8f;display:block;font-size:10px;">Rain rate</span>
          <strong>${wx.rain_in_hr.toFixed(2)} in/hr</strong>
        </div>
        <div>
          <span style="color:#6e7d8f;display:block;font-size:10px;">Snow rate</span>
          <strong>${wx.snow_in_hr.toFixed(2)} in/hr</strong>
        </div>
      </div>
    `
    : "";

  const breakdownRow = risk
    ? `<div style="margin-top:8px;padding-top:6px;border-top:1px solid #eef1f5;display:flex;gap:10px;font-size:10.5px;color:#526071;">
        <span>Wind: <strong style="color:${RISK_META[risk.wind_level].textColor};">${RISK_META[risk.wind_level].shortLabel}</strong></span>
        <span>Rain: <strong style="color:${RISK_META[risk.rain_level].textColor};">${RISK_META[risk.rain_level].shortLabel}</strong></span>
        <span>Snow: <strong style="color:${RISK_META[risk.snow_level].textColor};">${RISK_META[risk.snow_level].shortLabel}</strong></span>
      </div>`
    : "";

  return `
    <div style="width:248px;padding:10px 12px;background:#ffffff;font-family:'IBM Plex Sans',sans-serif;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding-right:16px;">
        <span style="font-size:12.5px;font-weight:600;color:#14202e;font-variant-numeric:tabular-nums;">Mile ${cp.milepost.toFixed(1)}</span>
        <span style="font-size:10.5px;font-weight:600;padding:2px 7px;border-radius:999px;background:${meta.bgColor};color:${meta.textColor};">${meta.label}</span>
      </div>
      <div style="margin-top:2px;font-size:11px;color:#526071;">
        ${escapeHtml(routeLabel)} · ${escapeHtml(formatShortDateTime(cp.eta))} (+${cp.hours_from_departure.toFixed(1)}h)
      </div>
      ${weatherRows}
      ${overrideBanner}
      ${breakdownRow}
    </div>
  `;
}
