# Weather-Aware Truck Routing

A full-stack **React + Django** dispatch application that compares **3 distinct truck routes**, samples hourly weather forecasts every **10 / 25 / 50 miles** at each checkpoint's estimated arrival time (ETA), applies load-weight wind escalation rules, recommends the safest balanced route, and visualizes a smooth **0–48 hour corridor weather heatmap**.

## Architecture

```text
React + TypeScript + Vite + Tailwind v4 + MapLibre GL JS (Vercel)
        │  /api/geocode/   /api/routes/analyze/   /api/health/
        ▼
Django 5 + Django REST Framework (Render)
        ├── Domain core (pure Python): geometry, risk, ranker, grid
        ├── Provider adapters:
        │     • Routing: Valhalla (costing: "truck") + OSRM fallback + optional Mapbox
        │     • Geocoding: Photon autocomplete (Nominatim fallback)
        │     • Weather: Open-Meteo batched hourly forecast (mph, in/hr)
        └── Caching (LocMemCache): geocode 24h, routes 30m, weather 15m
```

### Why this design
- **Guaranteed 3 distinct routes:** Queries Valhalla `costing: "truck"` with `alternates: 2`, filters overlapping duplicates via symmetric corridor proximity overlap, and supplements with perpendicular detour waypoints when the routing engine returns fewer than 3 distinct corridors (capped at `<= 2.1×` primary distance).
- **Exact mileage attribution:** Each checkpoint owns its Voronoi corridor segment (`[mid(prev, curr), mid(curr, next)]`), so `sum(segment_miles) == total_distance_miles` and the risk-colored map polyline matches the mileage breakdown bar exactly.
- **True 0–48h meteorological heatmap:** Open-Meteo gridded hourly forecast data (`~80–96` corridor cells) is flattened into `Float32Array` buffers on the client and rendered via Web Mercator-aligned bilinear interpolation onto a MapLibre `canvas` source with zero per-frame allocations and zero network fetches during scrubbing.

## Risk & Load Rules

| Condition | Low (0) | Moderate (1) | High (2) | Severe (3) | No Travel (4) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Wind (sustained mph) | `< 25` | `25–34.9` | `35–44.9` | `45–54.9` | `≥ 55` |
| Rain (`rain + showers`, in/hr) | `< 0.10` | `0.10–0.249` | `0.25–0.499` | `0.50–1.00` | `> 1.00` |
| Snow (`snowfall`, in/hr) | `< 0.5` | `0.5–0.99` | `1.0–1.99` | `2.0–3.0` | `> 3.0` |

**Load rules (strictly greater than):**
- `≥ 55 mph` → **No Travel** for any load
- `45–54.9 mph` + `> 30,000 lb` → **No Travel**
- `35–44.9 mph` + `> 40,000 lb` → **Severe**

**Combined checkpoint risk:** `max(wind_risk_after_load, rain_risk, snow_risk)`.

**Route recommendation tie-break order (ascending):**
1. Fewest **No Travel** miles *(safety guard so impassable routes never beat drivable routes)*
2. Fewest **Severe** miles
3. Fewest **High** miles
4. Lowest distance-weighted **average risk score**
5. Shortest **travel time**

If all routes contain `No Travel` miles, a prominent warning banner advises delaying departure or reducing load while still highlighting the least-hazardous option.

## Local Development

### Prerequisites
- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 20+ and npm

### 1. Backend (Django API)
```bash
cd backend
uv sync
uv run python manage.py runserver 8000
```
Health check: `http://127.0.0.1:8000/api/health/`

Run backend tests:
```bash
cd backend
uv run pytest -v
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

Run frontend checks:
```bash
cd frontend
npm run typecheck
npm run test -- --run
npm run build
```

## Environment Variables

See [backend/.env.example](backend/.env.example) and [frontend/.env.example](frontend/.env.example).

Key optional backend switches:
- `ROUTING_PROVIDER=valhalla|osrm|mapbox` (default: `valhalla`, keyless)
- `MAPBOX_ACCESS_TOKEN` (used when `ROUTING_PROVIDER=mapbox`)
- `CORS_ALLOWED_ORIGINS` (comma-separated allowed origins; `*.vercel.app` regex included)

## API Endpoints

- `GET /api/health/` — Service health and active provider names.
- `GET /api/geocode/?q=<query>&limit=6` — Cached Photon geocoding autocomplete (Nominatim fallback).
- `POST /api/routes/analyze/` — Accepts `{ origin, destination, departure_time, load_weight_lbs, spacing_miles }` and returns ranked routes, risk-colored polyline segments, ETA checkpoints, and the 49-hour (`0..48h`) weather heatmap grid.

## Deployment (Free Tier)

- **Backend (Render):** Use the included [render.yaml](render.yaml) blueprint (`rootDir: backend`, Gunicorn WSGI server, health check `/api/health/`). Set `CORS_ALLOWED_ORIGINS` to your Vercel URL after deploying the frontend.
- **Frontend (Vercel):** Import the repository with root directory `frontend`, framework preset `Vite`, and set `VITE_API_BASE_URL` to your Render backend URL. SPA routing is configured in [frontend/vercel.json](frontend/vercel.json).

## Walkthrough Outline (5–10 min Loom)
1. Problem overview and risk/load threshold rules.
2. Live demo with sample corridors (e.g., *Chicago → Denver*): compare 3 routes, stacked risk-mile bar, checkpoint popovers, and load-rule escalation (`35k → 45k lb`).
3. Toggle spacing (`10 / 25 / 50 mi`) and verify checkpoint counts match distance.
4. Scrub and play the 0–48h weather heatmap across Risk, Wind, Rain, and Snow layers, including the moving truck marker and peak-risk sparkline.
5. Quick code tour: pure domain modules (`backend/routing/domain/`), provider failover, and zero-allocation MapLibre canvas heatmap renderer (`frontend/src/lib/heatmapCanvas.ts`).
6. Automated test results (`pytest`, `vitest`, `tsc`, `vite build`).
