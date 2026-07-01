# HTML Website Design — GPSC Underground Cable System

**Date:** 2026-07-01
**Project:** GPSC Underground Cable System — Testing, Diagnostic and Condition Assessment
**Scope:** Replace the Streamlit UI with a multi-page HTML + FastAPI web application. The Python scoring engine and database layer are kept entirely unchanged.

---

## 1. Decision Log

- **Frontend approach:** Multi-page HTML (Option A) — one `.html` file per page, shared CSS/JS sidebar, no framework, no build step.
- **Backend approach:** FastAPI (`code/api.py`) serving both JSON API endpoints and static HTML files.
- **JS libraries:** Plotly.js (charts), Leaflet.js (maps), Deck.gl (3D route) — all via CDN.
- **Existing code unchanged:** `db.py`, `analysis/health_index.py`, `analysis/criteria.py`, `zone_data.py`, `UG.py` (Streamlit app remains functional in parallel).

---

## 2. Architecture

```
┌─────────────────────────────────────────────────┐
│                  Browser                         │
│  index.html │ map.html │ health-index.html │ … │
│         fetch("/api/…")                          │
└────────────────────┬────────────────────────────┘
                     │ HTTP/JSON
┌────────────────────▼────────────────────────────┐
│              FastAPI  (code/api.py)              │
│  GET /api/overview      POST /api/inspections    │
│  GET /api/manholes      DELETE /api/inspections  │
│  GET /api/health-index  GET /api/zones           │
│  GET /api/inspections   GET /api/topology        │
│  GET /api/risk-matrix                            │
├─────────────────────────────────────────────────┤
│  Reuses unchanged: db.py · analysis/ · zone_data │
└────────────────────┬────────────────────────────┘
                     │
              MySQL / PostgreSQL (Aiven)
              or demo data (no DB)
```

FastAPI serves:
- `/api/*` — JSON data endpoints
- `/` → redirects to `/pages/index.html`
- `/pages/*` and `/static/*` — HTML pages and static assets via `StaticFiles`

---

## 3. Backend API (`code/api.py`)

| Method | Endpoint | Returns | Existing caller |
|---|---|---|---|
| `GET` | `/api/overview` | KPIs, route HI, phase health, risk matrix points, defect list, action plan, test trends | `db.get_manholes_df()`, `db.get_phase_trend()`, `db.calculate_health_scores()` |
| `GET` | `/api/manholes` | All manholes with GPS, status, health score | `db.get_manholes_df()` |
| `GET` | `/api/inspections` | All inspection records | `db.get_inspections_df()` |
| `POST` | `/api/inspections` | Save new inspection, recalc HI | `db.save_inspection()` |
| `DELETE` | `/api/inspections/{id}` | Delete record | `db.delete_inspection()` |
| `GET` | `/api/health-index` | Component HI, maintenance priority, remaining life | `db.calculate_health_scores()`, `db.predict_remaining_life()` |
| `GET` | `/api/risk-matrix` | Per-manhole risk points for 5×5 grid | `db.get_manhole_risk_points()` |
| `GET` | `/api/inspections/{id}` | Single inspection record (for Load Past Record) | `db.load_inspection(id)` |
| `GET` | `/api/zones` | Zone names + asset lists | `zone_data.get_zone_names()` |
| `GET` | `/api/topology` | Node + edge list for network diagram | `db.get_manholes_df()` |

**Fallback:** If DB is not connected, every endpoint returns demo data from `zone_data.py`. No endpoint crashes.

**CORS:** Permissive for `localhost` in development; locked to production domain on deploy.

**New dependencies** (appended to `code/requirements.txt`):
```
fastapi
uvicorn[standard]
python-multipart
```

---

## 4. Frontend File Structure

```
web/
├── static/
│   ├── css/
│   │   └── main.css          # shared: sidebar, GPSC colors, cards, badges, tables
│   ├── js/
│   │   ├── nav.js            # sidebar render + active page highlight
│   │   └── api.js            # apiFetch() wrapper with loading spinner + error toast
│   └── icons/                # copied from assets/icons/
└── pages/
    ├── index.html            # Overview dashboard
    ├── inspection.html       # Inspection Sheet (2 sub-tabs)
    ├── edit.html             # Edit Data
    ├── map.html              # Manhole GPS Mapping
    ├── topology.html         # Network Topology
    ├── health-index.html     # Health Index & Risk Assessment
    └── 3d-route.html         # 3D Route (Sandbox)
```

**JS libraries per page (CDN only, no build step):**

| Library | Pages |
|---|---|
| Plotly.js | `index.html`, `health-index.html` |
| Leaflet.js | `index.html` (mini-map), `map.html` |
| Deck.gl | `3d-route.html` |

---

## 5. Page Designs

### 5.1 `index.html` — Overview Dashboard
- **Header bar:** "UNDERGROUND CABLE ROUTE FEEDER SUMMARY – 115 kV" · substation · date
- **Row 1 — KPI cards:** Manholes count · Joints count · Route length · Critical / Warning / Normal counts
- **Row 2:** Route Health Index gauge (Plotly) · 5×5 Risk Matrix (HTML colored table) · Latest Test Summary (A/B/C pass/fail)
- **Row 3:** Phase Health Summary table · Route Segment view (simplified SVG) · Defect & Issue Summary table
- **Row 4:** Risk Assessment per Phase · Recommended Action Plan
- **Row 5:** Test Trend line charts (IR / VLF Tan δ / PD — Plotly)
- **Row 6:** Mini GPS map (Leaflet, non-interactive) · Soonest End-of-Life banner
- **Data:** `GET /api/overview`

### 5.2 `inspection.html` — Inspection Sheet
- Zone + Manhole selector at top · Load Past Record dropdown
- **Sub-tab 1 ⚡ Electrical:** IR, PD, Tan δ, thermography, sheath current, visual status per phase A/B/C
- **Sub-tab 2 📋 Manhole Visual:** GPSC paper form — room, structure, duct counts, grounding, sign-off (Inspected / Witnessed / Reviewed)
- **Save button** → `POST /api/inspections`
- **Data:** `GET /api/zones` (for selectors)

### 5.3 `edit.html` — Edit Data
- Searchable, sortable HTML table of all inspection records
- Inline edit mode per row
- Delete button with confirmation modal
- CSV export button (client-side, built from table data)
- **Data:** `GET /api/inspections`

### 5.4 `map.html` — Manhole GPS Mapping
- Full-height Leaflet map
- Zone filter chips (All / Zone 1–9) · "Find manhole by name" search dropdown
- Colored pins: green = Normal · orange = Monitor · red = Abnormal
- Joint markers (★) in same condition color
- Popup per pin: name, zone, status badge, last inspection date, HI bar, phase condition matrix (A/B/C × IR/PD/Link Box/Current/Jacket)
- Cable route polylines per zone in zone color
- Legend below map
- **Data:** `GET /api/manholes`

### 5.5 `topology.html` — Network Topology
- SVG single-line cable route diagram
- Substations as labeled rectangles · manholes as circles · cables as lines
- Color-coded by condition status
- Click a node → side panel shows name, zone, status, HI, last inspection
- **Data:** `GET /api/topology`

### 5.6 `health-index.html` — Health Index & Risk Assessment
- Route HI gauge (Plotly) + per-zone breakdown progress bars
- 5×5 Risk Matrix (HTML table, click a cell → modal with manhole list)
- Component Health Breakdown bars: 6 components with score % and grade label (Very Good / Good / Fair / Poor / Very Poor)
- Maintenance Priority ranked list (priority = (100 − HI) × consequence)
- Weight Configuration: Standard Weights / Expert Weights toggle
- Predicted Remaining Life table per manhole
- **Data:** `GET /api/health-index`, `GET /api/risk-matrix`

### 5.7 `3d-route.html` — 3D Route (Sandbox)
- Deck.gl `ColumnLayer`: each manhole rendered as a 3D column (height + color = condition score)
- Tilt/rotate to view depth
- Optional Mapbox basemap (env var `MAPBOX_API_KEY`); falls back to OpenStreetMap
- **Data:** `GET /api/manholes`

---

## 6. Shared UI Components

### Sidebar (`nav.js`)
Rendered identically on every page. Links:
1. Overview
2. Inspection Sheet
3. Edit Data
4. Manhole GPS Mapping
5. Network Topology
6. Health Index & Risk Assessment
7. 3D Route (Sandbox)

Active page link highlighted. Sidebar collapsible on small screens.

### Color Scheme (`main.css`)
| Token | Value | Usage |
|---|---|---|
| `--primary` | `#0d7fa8` | Header, active nav, buttons |
| `--status-normal` | `#27ae60` | Normal badges, green pins |
| `--status-monitor` | `#f39c12` | Monitor badges, orange pins |
| `--status-abnormal` | `#e74c3c` | Abnormal badges, red pins |
| `--bg` | `#f4f6f9` | Page background |
| `--card` | `#ffffff` | Card backgrounds |

### `api.js` — `apiFetch(url, options)`
- Shows a loading spinner on the card while fetching
- On error: shows a red toast "Could not load data — showing demo values"
- Returns parsed JSON

---

## 7. Makefile Integration

New target added to `Makefile`:
```makefile
web:
    cd code && uvicorn api:app --reload --host 0.0.0.0 --port 8000
```

Usage:
```bash
make web      # starts the HTML web app at http://localhost:8000
make run      # still starts the Streamlit app at http://localhost:8501 (unchanged)
```

---

## 8. Deployment

Same environment variables as Streamlit (`DB_ENGINE`, `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`). `uvicorn` replaces `streamlit run`. Deployable to Railway, Render, Fly.io, or any VPS. No Node.js required.

---

## 9. Out of Scope

- User authentication / login
- Real-time WebSocket updates
- Mobile-first responsive redesign (desktop-first, same as current Streamlit app)
- Migrating away from MySQL/PostgreSQL
- Removing or replacing the Streamlit app
