# Weather-Aware Truck Routing

A full-stack **React + Django** web app built for truck drivers and dispatchers to choose the safest route based on weather, load weight, and travel time.

Normal navigation apps only look at speed and distance. For a heavy semi-truck, the fastest highway can also have high crosswinds or heavy snow right when you reach that stretch. This app generates **3 distinct route options**, checks the **forecast weather at the exact time your truck arrives at each checkpoint**, applies load-based wind rules, recommends the best balanced route, and displays a **0-48 hour corridor weather heatmap**.

## UI

<img width="1689" height="1322" alt="image" src="https://github.com/user-attachments/assets/ec101f6a-93cd-4521-b9fb-89dbd563209b" />

## How to Use

1. **Enter trip details** in the left panel:
   - **Origin and destination** using live autocomplete search (plus a swap button).
   - **Departure date and time**, so weather is checked for when your truck actually arrives at each milepost.
   - **Load weight (lb)** via the slider, number box, or quick presets (Light 15k, Mid 35k, Heavy 45k).
   - **Checkpoint spacing** (`10`, `25`, or `50 mi`). A smart default is picked automatically based on trip distance, and you can change it anytime.
   - You can also click one of the **3 sample corridors** to test right away.
2. **Compare the 3 routes.** Each route shows its highway corridor (such as `I-80` or `I-70`), distance, duration, arrival ETA, a **Recommended** badge with a short reason, peak wind, load escalations, and a **stacked risk-mile bar** proportional to actual mileage. Click any route card or dimmed route line on the map to highlight it.
3. **Inspect checkpoints and spacing.** Click **Inspect checkpoints** (or any checkpoint dot on the map) to see the milepost, ETA, wind speed and gusts, rain, snow, individual hazard ratings, and any load-weight warning. Lowering spacing from `50 mi` to `25 mi` or `10 mi` adds more checkpoints and can catch localized storm pockets that wider spacing skips.
4. **Explore the 0-48h weather heatmap.** Use the top-right controls to toggle **Risk**, **Wind**, **Rain**, **Snow**, or **Off** and adjust opacity. Use the bottom **0-48h forecast slider** (with the peak-risk sparkline behind it) or hit **Play** to watch weather move across the corridor alongside the moving truck marker at `+Xh`.

## Risk & Load Rules

At each checkpoint, sustained **wind**, **rain**, and **snow** are classified into five levels:

| Condition | Low (0) | Moderate (1) | High (2) | Severe (3) | No Travel (4) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Wind (sustained mph) | `< 25` | `25-34.9` | `35-44.9` | `45-54.9` | `>= 55` |
| Rain (`rain + showers`, in/hr) | `< 0.10` | `0.10-0.249` | `0.25-0.499` | `0.50-1.00` | `> 1.00` |
| Snow (`snowfall`, in/hr) | `< 0.5` | `0.5-0.99` | `1.0-1.99` | `2.0-3.0` | `> 3.0` |

To avoid gaps or overlaps at boundary values (like `34.6 mph` or `0.25 in/hr`), wind uses half-open ranges and rain/snow follow the exact upper bounds above.

**Load rules (strictly greater than):**
- `>= 55 mph` wind -> **No Travel** for any load
- `45-54.9 mph` + `> 30,000 lb` -> **No Travel**
- `35-44.9 mph` + `> 40,000 lb` -> **Severe**

**Combined checkpoint risk:** the worst of wind (after load rules), rain, and snow.

**Route recommendation tie-break order (ascending):**
1. Fewest **No Travel** miles *(put first so an impassable route never beats a drivable one)*
2. Fewest **Severe** miles
3. Fewest **High** miles
4. Lowest distance-weighted **average risk score**
5. Shortest **travel time**

If all 3 routes contain `No Travel` miles, a warning banner advises delaying departure or reducing load while still highlighting the least-hazardous option.

## How It Works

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

- **Pure domain layer:** Core math (`backend/routing/domain/`) has no HTTP or Django dependencies, keeping risk, sampling, mileage, and ranking logic easy to read and unit-test.
- **Routing and the 1,500 km edge case:** Uses keyless **Valhalla** (`costing: "truck"`, `alternates: 2`) by default, with an optional `MAPBOX_ACCESS_TOKEN` switch. Because the public Valhalla server caps total path distance at 1,500 km (~932 mi), long trips like Chicago to Denver automatically stop retrying doomed Valhalla detours and pull distinct extra corridors from **OSRM** (overlap-filtered and capped at `<= 2.1x` the primary distance). Interstate names are also normalized to clean labels like `I-80` and `I-70`.
- **Geocoding:** Uses **Photon** (built for search-as-you-type autocomplete) with a gentle **Nominatim** fallback if Photon fails.
- **Weather and ETA math:** Fetches **Open-Meteo** hourly forecasts in parallel batches (up to 75 coordinates per request). Wind and temperature are linearly interpolated between hours, wind direction is interpolated around 360 degrees, and rain/snow use the enclosing hourly bucket matching Open-Meteo's accumulation semantics.
- **Exact Voronoi mileage:** Each checkpoint owns the road from halfway to the previous checkpoint to halfway to the next. That keeps segment miles summing to the exact route distance, so the colored map segments match the mileage breakdown bar. Adjacent segments with the same risk are merged to draw fewer shapes.

## Heatmap & Map Performance

- **Why not RainViewer or density blobs?** RainViewer's free tier no longer provides future forecast radar tiles and limits zoom, and MapLibre's built-in `heatmap` layer shows point density rather than true weather values.
- **Smooth 0-48h client rendering:** The backend returns a compact corridor weather grid (up to 96 points across 49 hourly slots, roughly 145 KB total with routes and checkpoints). The frontend flattens it once into `Float32Array` buffers and renders **Web Mercator-aligned bilinear interpolation** onto a reused `ImageData` canvas inside `requestAnimationFrame`.
- **Result:** Zero extra API calls and zero per-frame allocations while scrubbing or playing, soft feathered edges outside the route corridor, and accurate alignment with highways at every zoom level. `No Travel` segments use a dashed purple stroke so they stand out from solid red `Severe` segments for colorblind safety.
- **Caching:** Geocode results are cached for 24h, routes for 30m, and weather for 15m, so changing spacing or re-running corridors is fast.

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

- `GET /api/health/`: Service health and active provider names.
- `GET /api/geocode/?q=<query>&limit=6`: Cached Photon geocoding autocomplete (Nominatim fallback).
- `POST /api/routes/analyze/`: Accepts `{ origin, destination, departure_time, load_weight_lbs, spacing_miles }` and returns ranked routes, risk-colored polyline segments, ETA checkpoints, and the 49-hour (`0..48h`) weather heatmap grid.
