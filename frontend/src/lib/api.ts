import type {
  AnalyzeRequestPayload,
  AnalyzeResponse,
  GeocodeResult,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(message: string, code = "request_error", status = 500) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

function extractErrorMessage(body: unknown, fallback: string): { message: string; code: string } {
  if (body && typeof body === "object" && "error" in body) {
    const err = (body as { error?: { message?: string; code?: string; details?: unknown } }).error;
    if (err) {
      let msg = err.message || fallback;
      // Surface first validation detail when available
      if (err.details && typeof err.details === "object") {
        const vals = Object.values(err.details as Record<string, unknown>);
        const first = vals[0];
        if (Array.isArray(first) && typeof first[0] === "string") {
          msg = first[0];
        } else if (typeof first === "string") {
          msg = first;
        }
      }
      return { message: msg, code: err.code || "request_error" };
    }
  }
  return { message: fallback, code: "request_error" };
}

export async function searchLocations(
  query: string,
  signal?: AbortSignal,
): Promise<GeocodeResult[]> {
  const q = query.trim();
  if (q.length < 2) return [];

  const resp = await fetch(`${API_BASE}/api/geocode/?q=${encodeURIComponent(q)}&limit=6`, {
    signal,
  });
  const body = await resp.json().catch(() => null);
  if (!resp.ok) {
    const { message, code } = extractErrorMessage(body, "Location search failed.");
    throw new ApiError(message, code, resp.status);
  }
  return (body?.results ?? []) as GeocodeResult[];
}

export async function analyzeRoutes(
  payload: AnalyzeRequestPayload,
  signal?: AbortSignal,
): Promise<AnalyzeResponse> {
  const resp = await fetch(`${API_BASE}/api/routes/analyze/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  const body = await resp.json().catch(() => null);
  if (!resp.ok) {
    const { message, code } = extractErrorMessage(
      body,
      "Unable to analyze routes. Verify locations and try again.",
    );
    throw new ApiError(message, code, resp.status);
  }
  return body as AnalyzeResponse;
}
