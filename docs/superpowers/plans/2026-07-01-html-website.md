# HTML Website Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Streamlit UI with a FastAPI backend + 7-page HTML/JS frontend, keeping all existing Python code (`db.py`, `analysis/`, `zone_data.py`, `UG.py`) untouched.

**Architecture:** `code/api.py` is the only new Python file — it exposes 10 REST endpoints by wrapping the existing `db.py` and `zone_data.py`. FastAPI serves both `/api/*` JSON and static HTML from `web/`. Each page is a standalone `.html` file that fetches its data and renders via Plotly.js / Leaflet.js (CDN only, no build step).

**Tech Stack:** Python 3.12, FastAPI, uvicorn, httpx (tests), pytest; Plotly.js 2.x, Leaflet.js 1.9, Deck.gl 9.x (all CDN).

## Global Constraints

- Never modify `code/db.py`, `code/zone_data.py`, `code/analysis/`, `code/UG.py`
- Every API endpoint must return demo data when `db.is_connected()` is False — never raise 5xx
- No CSS framework; no JS build step; all libraries via CDN
- GPSC colors: primary `#0d7fa8`; Normal `#27ae60`; Monitor `#f39c12`; Abnormal `#e74c3c`
- All HTML pages include `/static/css/main.css`, `/static/js/nav.js`, `/static/js/api.js`
- Test file: `code/tests/test_api.py` — runs with `cd code && pytest tests/test_api.py -v`

---

## File Map

| Action | Path | Responsibility |
|---|---|---|
| Create | `code/api.py` | FastAPI app — all 10 endpoints + static file serving |
| Modify | `code/requirements.txt` | Add fastapi, uvicorn[standard], python-multipart, httpx |
| Modify | `Makefile` | Add `make web` target |
| Create | `code/tests/test_api.py` | API endpoint tests (no-DB / demo-fallback mode) |
| Create | `web/static/css/main.css` | GPSC color scheme, sidebar layout, cards, badges |
| Create | `web/static/js/nav.js` | Sidebar renderer, active-page highlight |
| Create | `web/static/js/api.js` | `apiFetch()` wrapper with spinner + error toast |
| Create | `web/pages/index.html` | Overview dashboard |
| Create | `web/pages/inspection.html` | Inspection Sheet (2 sub-tabs) |
| Create | `web/pages/edit.html` | Edit Data (search, inline edit, delete, CSV) |
| Create | `web/pages/map.html` | Manhole GPS Mapping (Leaflet) |
| Create | `web/pages/topology.html` | Network Topology (SVG) |
| Create | `web/pages/health-index.html` | Health Index & Risk Assessment |
| Create | `web/pages/3d-route.html` | 3D Route Sandbox (Deck.gl) |

---

## Task 1: Backend Foundation

**Files:**
- Modify: `code/requirements.txt`
- Create: `code/api.py`
- Modify: `Makefile`
- Create: `code/tests/test_api.py`

**Interfaces:**
- Produces: `app` (FastAPI instance importable as `from api import app`), `GET /api/health` → `{"status": "ok", "db": bool}`

- [ ] **Step 1: Add dependencies to requirements.txt**

Append these 4 lines to `code/requirements.txt`:
```
fastapi==0.115.12
uvicorn[standard]==0.34.3
python-multipart==0.0.20
httpx==0.28.1
```

- [ ] **Step 2: Write the failing test**

Create `code/tests/test_api.py`:
```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from api import app

client = TestClient(app)


def test_health_returns_200():
    r = client.get("/api/health")
    assert r.status_code == 200


def test_health_shape():
    r = client.get("/api/health")
    body = r.json()
    assert "status" in body
    assert "db" in body
    assert isinstance(body["db"], bool)


def test_root_redirects():
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (301, 302, 307, 308)
```

- [ ] **Step 3: Run test to verify it fails**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: `ModuleNotFoundError: No module named 'api'`

- [ ] **Step 4: Install new dependencies**

```
cd code && ..\\.venv\\Scripts\\pip install fastapi==0.115.12 "uvicorn[standard]==0.34.3" python-multipart==0.0.20 httpx==0.28.1
```

- [ ] **Step 5: Create `code/api.py`**

```python
import os, sys
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.dirname(__file__))
import db
import zone_data

app = FastAPI(title="GPSC Underground Cable API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_WEB = Path(__file__).parent.parent / "web"

if (_WEB / "static").is_dir():
    app.mount("/static", StaticFiles(directory=str(_WEB / "static")), name="static")
if (_WEB / "pages").is_dir():
    app.mount("/pages", StaticFiles(directory=str(_WEB / "pages")), name="pages")


@app.get("/")
def root():
    return RedirectResponse("/pages/index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "db": db.is_connected()}
```

- [ ] **Step 6: Run test to verify it passes**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: `3 passed`

- [ ] **Step 7: Add `make web` to Makefile**

In `Makefile`, change the `.PHONY` line to:
```makefile
.PHONY: help install env run web seed test clean
```

Add this target after `run:`:
```makefile
web: install ## Run the HTML web app at http://localhost:8000
	$(BIN)/uvicorn code.api:app --reload --host 0.0.0.0 --port 8000
```

- [ ] **Step 8: Smoke test the server**

```
make web
```
Open `http://localhost:8000/api/health` — expect `{"status":"ok","db":false}`. Stop server (Ctrl+C).

- [ ] **Step 9: Commit**

```
git add code/api.py code/requirements.txt code/tests/test_api.py Makefile
git commit -m "feat: add FastAPI backend foundation with health endpoint"
```

---

## Task 2: Manholes, Zones & Topology Endpoints

**Files:**
- Modify: `code/api.py`
- Modify: `code/tests/test_api.py`

**Interfaces:**
- Consumes: `db.get_manholes_df()` → DataFrame cols: Name, Zone, Feeder, Phase, Latitude, Longitude, Status, `Last Inspected`, `Health Score`, `Has Joint`; `zone_data.ZONES`, `zone_data.get_zone_names()`
- Produces:
  - `GET /api/manholes` → `{"manholes": [{"name":str,"zone":str,"feeder":str,"phase":str,"latitude":float,"longitude":float,"status":str,"last_inspected":str,"health_score":float,"has_joint":bool}, ...]}`
  - `GET /api/zones` → `{"zones": ["All Zones","Zone 1",...,"F0658"]}`
  - `GET /api/topology` → `{"nodes":[{"id":str,"label":str,"zone":str,"type":"manhole"|"substation","status":str,"hi":float},...], "edges":[{"from":str,"to":str,"zone":str},...] }`

- [ ] **Step 1: Write failing tests**

Append to `code/tests/test_api.py`:
```python
def test_manholes_returns_list():
    r = client.get("/api/manholes")
    assert r.status_code == 200
    body = r.json()
    assert "manholes" in body
    assert isinstance(body["manholes"], list)


def test_manholes_shape():
    r = client.get("/api/manholes")
    items = r.json()["manholes"]
    if items:
        m = items[0]
        assert "name" in m and "zone" in m and "status" in m
        assert "latitude" in m and "longitude" in m
        assert "health_score" in m and "has_joint" in m


def test_zones_returns_list():
    r = client.get("/api/zones")
    assert r.status_code == 200
    body = r.json()
    assert "zones" in body
    assert "All Zones" in body["zones"]


def test_topology_shape():
    r = client.get("/api/topology")
    assert r.status_code == 200
    body = r.json()
    assert "nodes" in body and "edges" in body
    assert isinstance(body["nodes"], list)
```

- [ ] **Step 2: Run to verify failure**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py::test_manholes_returns_list -v
```
Expected: `FAILED` — 404

- [ ] **Step 3: Implement the three endpoints in `code/api.py`**

Add after the `health()` function:
```python
def _demo_manholes():
    df = zone_data.get_default_manholes_df()
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "name": str(r["Name"]),
            "zone": str(r["Zone"]),
            "feeder": "",
            "phase": "",
            "latitude": float(r["Latitude"]),
            "longitude": float(r["Longitude"]),
            "status": "Normal",
            "last_inspected": "",
            "health_score": 0.0,
            "has_joint": False,
        })
    return rows


def _df_manholes_to_list(df):
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "name": str(r.get("Name", "")),
            "zone": str(r.get("Zone", "")),
            "feeder": str(r.get("Feeder", "")),
            "phase": str(r.get("Phase", "")),
            "latitude": float(r.get("Latitude") or 0.0),
            "longitude": float(r.get("Longitude") or 0.0),
            "status": str(r.get("Status", "Normal")),
            "last_inspected": str(r.get("Last Inspected", "")),
            "health_score": float(r.get("Health Score") or 0.0),
            "has_joint": bool(r.get("Has Joint") or False),
        })
    return rows


@app.get("/api/manholes")
def manholes():
    if not db.is_connected():
        return {"manholes": _demo_manholes()}
    df = db.get_manholes_df()
    return {"manholes": _df_manholes_to_list(df)}


@app.get("/api/zones")
def zones():
    return {"zones": zone_data.get_zone_names()}


@app.get("/api/topology")
def topology():
    if not db.is_connected():
        demo = _demo_manholes()
    else:
        demo = _df_manholes_to_list(db.get_manholes_df())

    nodes, edges = [], []
    seen = set()
    for mh in demo:
        nid = mh["name"]
        if nid not in seen:
            seen.add(nid)
            is_mh = nid.startswith("MH")
            nodes.append({
                "id": nid,
                "label": nid,
                "zone": mh["zone"],
                "type": "manhole" if is_mh else "substation",
                "status": mh["status"],
                "hi": mh["health_score"],
            })

    # Build edges: connect nodes in zone order
    by_zone: dict = {}
    for n in nodes:
        by_zone.setdefault(n["zone"], []).append(n["id"])
    for z, ids in by_zone.items():
        for i in range(len(ids) - 1):
            edges.append({"from": ids[i], "to": ids[i + 1], "zone": z})

    return {"nodes": nodes, "edges": edges}
```

- [ ] **Step 4: Run tests to verify they pass**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: all tests pass

- [ ] **Step 5: Commit**

```
git add code/api.py code/tests/test_api.py
git commit -m "feat: add manholes, zones, topology API endpoints"
```

---

## Task 3: Inspections CRUD Endpoints

**Files:**
- Modify: `code/api.py`
- Modify: `code/tests/test_api.py`

**Interfaces:**
- Consumes: `db.get_inspections_df()` → DataFrame (raw `inspections` table, lowercase cols: id, manhole_name, inspect_date, zone, ir_value, pd_value, tan_delta, overall_status, ...); `db.load_inspection(id)` → dict; `db.save_inspection(data)` → bool; `db.delete_inspection(id)` → bool
- Produces:
  - `GET /api/inspections` → `{"inspections": [{"id":int, "manhole_name":str, "inspect_date":str, "zone":str, "overall_status":str, ...}, ...]}`
  - `GET /api/inspections/{id}` → dict of single record
  - `POST /api/inspections` → `{"ok": bool}`
  - `DELETE /api/inspections/{id}` → `{"ok": bool}`

- [ ] **Step 1: Write failing tests**

Append to `code/tests/test_api.py`:
```python
def test_inspections_returns_list():
    r = client.get("/api/inspections")
    assert r.status_code == 200
    body = r.json()
    assert "inspections" in body
    assert isinstance(body["inspections"], list)


def test_inspections_by_id_404_when_no_db():
    r = client.get("/api/inspections/999")
    # No DB → empty response, not a server error
    assert r.status_code in (200, 404)


def test_delete_inspection_no_db_returns_ok_false():
    r = client.delete("/api/inspections/1")
    assert r.status_code == 200
    assert r.json()["ok"] is False


def test_save_inspection_no_db_returns_ok_false():
    r = client.post("/api/inspections", json={"manhole_name": "MH-1-001", "zone": "Zone 1"})
    assert r.status_code == 200
    assert r.json()["ok"] is False
```

- [ ] **Step 2: Run to verify failure**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py::test_inspections_returns_list -v
```
Expected: `FAILED` — 404

- [ ] **Step 3: Implement CRUD endpoints in `code/api.py`**

```python
from fastapi import Body

@app.get("/api/inspections")
def inspections():
    if not db.is_connected():
        return {"inspections": []}
    df = db.get_inspections_df()
    if df.empty:
        return {"inspections": []}
    df = df.fillna("")
    records = []
    for _, r in df.iterrows():
        row = {}
        for k, v in r.items():
            if hasattr(v, "item"):
                v = v.item()
            row[str(k)] = str(v) if not isinstance(v, (int, float, bool)) else v
        records.append(row)
    return {"inspections": records}


@app.get("/api/inspections/{inspection_id}")
def inspection_by_id(inspection_id: int):
    if not db.is_connected():
        return {}
    rec = db.load_inspection(inspection_id)
    if not rec:
        return {}
    cleaned = {}
    for k, v in rec.items():
        cleaned[str(k)] = str(v) if v is not None and not isinstance(v, (int, float, bool)) else v
    return cleaned


@app.post("/api/inspections")
def save_inspection(data: dict = Body(...)):
    if not db.is_connected():
        return {"ok": False, "error": "No database connection"}
    ok = db.save_inspection(data)
    return {"ok": bool(ok)}


@app.delete("/api/inspections/{inspection_id}")
def delete_inspection(inspection_id: int):
    if not db.is_connected():
        return {"ok": False, "error": "No database connection"}
    ok = db.delete_inspection(inspection_id)
    return {"ok": bool(ok)}
```

- [ ] **Step 4: Run tests**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: all tests pass

- [ ] **Step 5: Commit**

```
git add code/api.py code/tests/test_api.py
git commit -m "feat: add inspections CRUD endpoints"
```

---

## Task 4: Overview Endpoint

**Files:**
- Modify: `code/api.py`
- Modify: `code/tests/test_api.py`

**Interfaces:**
- Consumes: `db.get_manholes_df()`, `db.get_phase_trend()` → `{"A":"→","B":"→","C":"→"}`, `db.get_manhole_risk_points()`, `db.predict_remaining_life()`
- Produces: `GET /api/overview` → `{"kpis":{manholes,joints,critical,warning,normal}, "route_hi":float, "route_hi_band":str, "phase_health":[{phase,health,risk,trend},...], "risk_points":[...], "end_of_life":{manhole,zone,remaining_years,hi,confidence}|null}`

- [ ] **Step 1: Write failing test**

Append to `code/tests/test_api.py`:
```python
def test_overview_shape():
    r = client.get("/api/overview")
    assert r.status_code == 200
    body = r.json()
    assert "kpis" in body
    assert "route_hi" in body
    assert "phase_health" in body
    assert "risk_points" in body
    kpis = body["kpis"]
    assert "manholes" in kpis and "critical" in kpis and "normal" in kpis
```

- [ ] **Step 2: Run to verify failure**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py::test_overview_shape -v
```
Expected: `FAILED` — 404

- [ ] **Step 3: Implement `GET /api/overview` in `code/api.py`**

```python
import analysis.health_index as _hix

_STATUS_COLOR = {"Normal": "#27ae60", "Monitor": "#f39c12", "Abnormal": "#e74c3c"}
_RISK_LABEL = {1: "LOW", 2: "LOW", 3: "MEDIUM", 4: "HIGH", 5: "CRITICAL"}

PHASE_RISK_THRESHOLDS = {"CRITICAL": 5, "HIGH": 4, "MEDIUM": 3, "LOW": 2}


def _phase_risk(hi: float) -> str:
    l = _hix.likelihood(hi)
    return _RISK_LABEL.get(l, "LOW")


@app.get("/api/overview")
def overview():
    if not db.is_connected():
        demo = _demo_manholes()
        total = len(demo)
        return {
            "kpis": {"manholes": total, "joints": 0, "critical": 0, "warning": 0, "normal": total},
            "route_hi": 0.0,
            "route_hi_band": "No Data",
            "phase_health": [
                {"phase": "A", "health": 0.0, "risk": "LOW", "trend": "→"},
                {"phase": "B", "health": 0.0, "risk": "LOW", "trend": "→"},
                {"phase": "C", "health": 0.0, "risk": "LOW", "trend": "→"},
            ],
            "risk_points": [],
            "end_of_life": None,
        }

    mh_df = db.get_manholes_df()
    manholes_list = _df_manholes_to_list(mh_df)
    total = len(manholes_list)
    joints = sum(1 for m in manholes_list if m["has_joint"])
    critical = sum(1 for m in manholes_list if m["status"] == "Abnormal")
    warning = sum(1 for m in manholes_list if m["status"] == "Monitor")
    normal = total - critical - warning

    scores = [m["health_score"] for m in manholes_list if m["health_score"] > 0]
    route_hi = round(sum(scores) / len(scores), 1) if scores else 0.0
    route_hi_band = _hix.health_band(route_hi)

    trend = db.get_phase_trend()
    phase_scores: dict = {"A": [], "B": [], "C": []}
    for m in manholes_list:
        p = m.get("phase", "").upper()
        if p in phase_scores:
            phase_scores[p].append(m["health_score"])
    phase_health = []
    for ph in ("A", "B", "C"):
        vals = phase_scores[ph]
        hi = round(sum(vals) / len(vals), 1) if vals else 0.0
        phase_health.append({"phase": ph, "health": hi, "risk": _phase_risk(hi), "trend": trend.get(ph, "→")})

    risk_points = db.get_manhole_risk_points()

    life = db.predict_remaining_life()
    eol = None
    for item in life:
        if item.get("remaining_years") is not None:
            eol = {
                "manhole": item["manhole"],
                "zone": item["zone"],
                "remaining_years": item["remaining_years"],
                "hi": item["current_hi"],
                "confidence": item["confidence"],
            }
            break

    return {
        "kpis": {"manholes": total, "joints": joints, "critical": critical, "warning": warning, "normal": normal},
        "route_hi": route_hi,
        "route_hi_band": route_hi_band,
        "phase_health": phase_health,
        "risk_points": risk_points,
        "end_of_life": eol,
    }
```

- [ ] **Step 4: Run tests**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: all pass

- [ ] **Step 5: Commit**

```
git add code/api.py code/tests/test_api.py
git commit -m "feat: add overview API endpoint"
```

---

## Task 5: Health Index & Risk Matrix Endpoints

**Files:**
- Modify: `code/api.py`
- Modify: `code/tests/test_api.py`

**Interfaces:**
- Consumes: `db.calculate_health_scores(zone)` → `{"scores":[6 floats],"likelihood":[6 ints],"consequence":[6 ints],"remarks":[6 strs],"total":int}`; `db.get_manhole_risk_points(zone)` → list of dicts with keys: name, zone, hi, band, likelihood, consequence; `db.predict_remaining_life(zone)` → list of dicts
- Produces:
  - `GET /api/health-index?zone=All+Zones` → `{"components":[{name,score,likelihood,consequence,remark}],"route_hi":float,"remaining_life":[...],"total_assets":int}`
  - `GET /api/risk-matrix?zone=All+Zones` → `{"points":[{name,zone,hi,band,likelihood,consequence}]}`

- [ ] **Step 1: Write failing tests**

Append to `code/tests/test_api.py`:
```python
def test_health_index_shape():
    r = client.get("/api/health-index")
    assert r.status_code == 200
    body = r.json()
    assert "components" in body
    assert "route_hi" in body
    assert "remaining_life" in body
    assert isinstance(body["components"], list)


def test_risk_matrix_shape():
    r = client.get("/api/risk-matrix")
    assert r.status_code == 200
    body = r.json()
    assert "points" in body
    assert isinstance(body["points"], list)
```

- [ ] **Step 2: Run to verify failure**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py::test_health_index_shape -v
```
Expected: `FAILED` — 404

- [ ] **Step 3: Implement endpoints in `code/api.py`**

```python
from typing import Optional

_COMPONENT_NAMES = [
    "Health Index based on Aging",
    "Feeder Health Index",
    "Cable Health Index",
    "Joint Health Index",
    "Manhole Health Index",
    "Spare Part Availability Index",
]


@app.get("/api/health-index")
def health_index(zone: Optional[str] = "All Zones"):
    if not db.is_connected():
        return {
            "components": [
                {"name": n, "score": 0.0, "likelihood": 1, "consequence": 3, "remark": "No data"}
                for n in _COMPONENT_NAMES
            ],
            "route_hi": 0.0,
            "remaining_life": [],
            "total_assets": 0,
        }
    result = db.calculate_health_scores(zone if zone != "All Zones" else None)
    scores = result.get("scores", [0.0] * 6)
    likes = result.get("likelihood", [1] * 6)
    cons = result.get("consequence", [3] * 6)
    remarks = result.get("remarks", [""] * 6)
    components = [
        {"name": _COMPONENT_NAMES[i], "score": scores[i], "likelihood": likes[i],
         "consequence": cons[i], "remark": remarks[i]}
        for i in range(6)
    ]
    valid = [s for s in scores if s > 0]
    route_hi = round(sum(valid) / len(valid), 1) if valid else 0.0
    life = db.predict_remaining_life(zone if zone != "All Zones" else None)
    return {
        "components": components,
        "route_hi": route_hi,
        "remaining_life": life,
        "total_assets": result.get("total", 0),
    }


@app.get("/api/risk-matrix")
def risk_matrix(zone: Optional[str] = "All Zones"):
    if not db.is_connected():
        return {"points": []}
    points = db.get_manhole_risk_points(zone if zone != "All Zones" else None)
    return {"points": points}
```

- [ ] **Step 4: Run all tests**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/test_api.py -v
```
Expected: all pass

- [ ] **Step 5: Commit**

```
git add code/api.py code/tests/test_api.py
git commit -m "feat: add health-index and risk-matrix API endpoints"
```

---

## Task 6: Shared CSS & JS Assets

**Files:**
- Create: `web/static/css/main.css`
- Create: `web/static/js/nav.js`
- Create: `web/static/js/api.js`
- Create: `web/static/icons/` (copy from `assets/icons/`)
- Create: `web/pages/` (empty directory placeholder)

**Interfaces:**
- Produces: `nav.init(pageId)` function; `apiFetch(url)` → Promise\<object|null\>

- [ ] **Step 1: Create directory structure**

```
mkdir -p web/static/css web/static/js web/static/icons web/pages
```
Then copy icons:
```
cp assets/icons/*.png web/static/icons/
```

- [ ] **Step 2: Create `web/static/css/main.css`**

```css
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

:root {
  --primary: #0d7fa8;
  --primary-dark: #0a5f7f;
  --normal: #27ae60;
  --monitor: #f39c12;
  --abnormal: #e74c3c;
  --bg: #f4f6f9;
  --card: #ffffff;
  --sidebar-w: 240px;
  --text: #2c3e50;
  --muted: #7f8c8d;
  --border: #e0e4ea;
}

body { font-family: 'Segoe UI', Arial, sans-serif; background: var(--bg); color: var(--text); display: flex; min-height: 100vh; }

/* ── Sidebar ── */
#sidebar { width: var(--sidebar-w); min-height: 100vh; background: #1a2332; color: #fff; display: flex; flex-direction: column; flex-shrink: 0; position: fixed; top: 0; left: 0; bottom: 0; z-index: 100; overflow-y: auto; }
.sidebar-header { padding: 20px 16px 12px; border-bottom: 1px solid rgba(255,255,255,.1); }
.sidebar-logo { font-size: 22px; font-weight: 800; color: var(--primary); letter-spacing: 1px; }
.sidebar-title { font-size: 11px; color: rgba(255,255,255,.5); margin-top: 4px; text-transform: uppercase; letter-spacing: .5px; }
.sidebar-subtitle { font-size: 12px; color: rgba(255,255,255,.6); margin-top: 10px; }
.sidebar-nav { padding: 10px 0; flex: 1; }
.nav-item { display: flex; align-items: center; gap: 10px; padding: 10px 16px; color: rgba(255,255,255,.75); text-decoration: none; font-size: 13.5px; transition: background .15s, color .15s; cursor: pointer; }
.nav-item:hover { background: rgba(255,255,255,.08); color: #fff; }
.nav-item.active { background: var(--primary); color: #fff; font-weight: 600; }
.nav-icon { font-size: 16px; width: 20px; text-align: center; }

/* ── Main layout ── */
.main-content { margin-left: var(--sidebar-w); flex: 1; padding: 24px; min-height: 100vh; }

/* ── Cards ── */
.card { background: var(--card); border-radius: 10px; padding: 18px 20px; box-shadow: 0 1px 4px rgba(0,0,0,.08); margin-bottom: 16px; }
.card-title { font-size: 12px; font-weight: 700; color: var(--primary); text-transform: uppercase; letter-spacing: .6px; margin-bottom: 12px; padding-bottom: 8px; border-bottom: 2px solid var(--primary); }

/* ── KPI strip ── */
.kpi-row { display: flex; gap: 14px; flex-wrap: wrap; margin-bottom: 16px; }
.kpi-card { background: var(--card); border-radius: 10px; padding: 16px 20px; flex: 1; min-width: 130px; box-shadow: 0 1px 4px rgba(0,0,0,.08); display: flex; align-items: center; gap: 14px; }
.kpi-icon { font-size: 28px; }
.kpi-value { font-size: 28px; font-weight: 800; line-height: 1; }
.kpi-label { font-size: 12px; color: var(--muted); margin-top: 2px; }

/* ── Status badges ── */
.badge { display: inline-block; padding: 2px 9px; border-radius: 20px; font-size: 11px; font-weight: 700; text-transform: uppercase; }
.badge-normal { background: var(--normal); color: #fff; }
.badge-monitor { background: var(--monitor); color: #000; }
.badge-abnormal { background: var(--abnormal); color: #fff; }
.badge-good { background: var(--normal); color: #fff; }

/* ── Tables ── */
.data-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.data-table th { background: var(--primary); color: #fff; padding: 9px 12px; text-align: left; font-weight: 600; font-size: 12px; }
.data-table td { padding: 8px 12px; border-bottom: 1px solid var(--border); }
.data-table tr:hover td { background: #f0f7fb; }

/* ── Grid helpers ── */
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; }

/* ── Progress bars ── */
.progress-bar { height: 10px; border-radius: 5px; background: var(--border); overflow: hidden; margin-top: 6px; }
.progress-fill { height: 100%; border-radius: 5px; transition: width .4s; }

/* ── Risk matrix ── */
.risk-matrix { border-collapse: separate; border-spacing: 3px; }
.risk-matrix th { font-size: 11px; font-weight: 600; color: var(--muted); padding: 4px 6px; text-align: center; }
.risk-cell { width: 56px; height: 46px; border-radius: 6px; cursor: pointer; text-align: center; font-size: 11px; font-weight: 700; color: #fff; vertical-align: middle; }
.risk-L { background: #27ae60; } .risk-M { background: #f39c12; } .risk-H { background: #e67e22; } .risk-C { background: #e74c3c; }

/* ── Tabs ── */
.tab-bar { display: flex; gap: 0; border-bottom: 2px solid var(--border); margin-bottom: 16px; }
.tab-btn { padding: 10px 20px; background: none; border: none; cursor: pointer; font-size: 14px; color: var(--muted); border-bottom: 3px solid transparent; margin-bottom: -2px; font-weight: 500; }
.tab-btn.active { color: var(--primary); border-bottom-color: var(--primary); font-weight: 700; }
.tab-panel { display: none; } .tab-panel.active { display: block; }

/* ── Form fields ── */
.form-group { margin-bottom: 14px; }
.form-label { font-size: 12px; font-weight: 600; color: var(--muted); display: block; margin-bottom: 4px; }
.form-control { width: 100%; padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px; font-size: 13px; color: var(--text); background: #fff; }
.form-control:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 2px rgba(13,127,168,.15); }
select.form-control { cursor: pointer; }

/* ── Buttons ── */
.btn { display: inline-flex; align-items: center; gap: 6px; padding: 8px 16px; border-radius: 7px; border: none; cursor: pointer; font-size: 13px; font-weight: 600; transition: opacity .15s; }
.btn:hover { opacity: .88; }
.btn-primary { background: var(--primary); color: #fff; }
.btn-danger { background: var(--abnormal); color: #fff; }
.btn-secondary { background: var(--border); color: var(--text); }

/* ── Toast + loading ── */
.error-toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: var(--abnormal); color: #fff; padding: 10px 22px; border-radius: 8px; font-size: 13px; z-index: 9999; box-shadow: 0 4px 12px rgba(0,0,0,.2); }
#global-spinner { display: none; position: fixed; top: 0; left: 0; right: 0; height: 3px; background: linear-gradient(90deg, var(--primary) 30%, transparent); z-index: 9998; animation: slide 1s infinite linear; }
@keyframes slide { 0%{transform:translateX(-100%)} 100%{transform:translateX(100%)} }

/* ── Page header ── */
.page-header { background: linear-gradient(135deg, var(--primary) 0%, var(--primary-dark) 100%); color: #fff; padding: 16px 20px; border-radius: 10px; margin-bottom: 20px; }
.page-header h1 { font-size: 18px; font-weight: 800; letter-spacing: .3px; }
.page-header p { font-size: 12px; opacity: .8; margin-top: 3px; }

/* ── Modal ── */
.modal-overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.4); z-index: 200; align-items: center; justify-content: center; }
.modal-overlay.open { display: flex; }
.modal { background: #fff; border-radius: 12px; padding: 24px; max-width: 440px; width: 90%; box-shadow: 0 8px 32px rgba(0,0,0,.2); }
.modal h3 { font-size: 16px; margin-bottom: 12px; }
.modal-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 20px; }
```

- [ ] **Step 3: Create `web/static/js/nav.js`**

```javascript
const NAV_ITEMS = [
  { id: 'overview',    label: 'Overview',                      href: '/pages/index.html',        icon: '📊' },
  { id: 'inspection',  label: 'Inspection Sheet',              href: '/pages/inspection.html',   icon: '⚡' },
  { id: 'edit',        label: 'Edit Data',                     href: '/pages/edit.html',         icon: '✏️' },
  { id: 'map',         label: 'Manhole GPS Mapping',           href: '/pages/map.html',          icon: '🗺️' },
  { id: 'topology',    label: 'Network Topology',              href: '/pages/topology.html',     icon: '🔗' },
  { id: 'health',      label: 'Health Index & Risk',           href: '/pages/health-index.html', icon: '📋' },
  { id: '3d',          label: '3D Route (Sandbox)',            href: '/pages/3d-route.html',     icon: '🗽' },
];

const nav = {
  init(activeId) {
    document.getElementById('sidebar').innerHTML = `
      <div class="sidebar-header">
        <div class="sidebar-logo">GPSC</div>
        <div class="sidebar-title">Underground Cable System</div>
        <div class="sidebar-subtitle">Select Page:</div>
      </div>
      <nav class="sidebar-nav">
        ${NAV_ITEMS.map(it => `
          <a href="${it.href}" class="nav-item${it.id === activeId ? ' active' : ''}">
            <span class="nav-icon">${it.icon}</span>
            <span class="nav-label">${it.label}</span>
          </a>`).join('')}
      </nav>`;
  }
};
```

- [ ] **Step 4: Create `web/static/js/api.js`**

```javascript
const apiFetch = async (url) => {
  const spinner = document.getElementById('global-spinner');
  if (spinner) spinner.style.display = 'block';
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (e) {
    const t = document.createElement('div');
    t.className = 'error-toast';
    t.textContent = `Could not load data — ${e.message}`;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 5000);
    return null;
  } finally {
    if (spinner) spinner.style.display = 'none';
  }
};
```

- [ ] **Step 5: Verify server serves static files**

```
make web
```
Open `http://localhost:8000/static/css/main.css` — expect the CSS text. Open `http://localhost:8000/static/js/nav.js` — expect the JS text. Stop server.

- [ ] **Step 6: Commit**

```
git add web/
git commit -m "feat: add shared CSS and JS assets"
```

---

## Task 7: index.html — Overview Dashboard

**Files:**
- Create: `web/pages/index.html`

**Interfaces:**
- Consumes: `GET /api/overview` shape from Task 4

- [ ] **Step 1: Create `web/pages/index.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Overview — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js" defer></script>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" defer></script>
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>UNDERGROUND CABLE ROUTE FEEDER SUMMARY — 115 kV</h1>
    <p>Global Power Synergy Public Company Limited (GPSC) · <span id="hdr-date"></span></p>
  </div>

  <!-- KPI row -->
  <div class="kpi-row" id="kpi-row">
    <div class="kpi-card"><span class="kpi-icon">🔵</span><div><div class="kpi-value" id="kpi-manholes">—</div><div class="kpi-label">Manholes</div></div></div>
    <div class="kpi-card"><span class="kpi-icon">🔗</span><div><div class="kpi-value" id="kpi-joints">—</div><div class="kpi-label">Joints</div></div></div>
    <div class="kpi-card"><span class="kpi-icon">🔴</span><div><div class="kpi-value" id="kpi-critical" style="color:var(--abnormal)">—</div><div class="kpi-label">Critical</div></div></div>
    <div class="kpi-card"><span class="kpi-icon">🟠</span><div><div class="kpi-value" id="kpi-warning" style="color:var(--monitor)">—</div><div class="kpi-label">Warning</div></div></div>
    <div class="kpi-card"><span class="kpi-icon">🟢</span><div><div class="kpi-value" id="kpi-normal" style="color:var(--normal)">—</div><div class="kpi-label">Normal</div></div></div>
  </div>

  <div class="grid-3">
    <!-- Route Health Index -->
    <div class="card">
      <div class="card-title">📈 Route Health Index</div>
      <div id="gauge-chart" style="height:200px"></div>
      <div style="text-align:center;font-size:13px;color:var(--muted)" id="hi-band"></div>
    </div>

    <!-- Risk Matrix -->
    <div class="card">
      <div class="card-title">⚠️ Risk Matrix (5×5)</div>
      <div id="risk-matrix-container"></div>
    </div>

    <!-- Phase Health -->
    <div class="card">
      <div class="card-title">📋 Phase Health Summary</div>
      <table class="data-table" id="phase-table">
        <thead><tr><th>Phase</th><th>Health</th><th>Risk</th><th>Trend</th></tr></thead>
        <tbody id="phase-tbody"></tbody>
      </table>
    </div>
  </div>

  <!-- End of life banner -->
  <div class="card" id="eol-banner" style="display:none;background:#fff3cd;border-left:4px solid var(--monitor)">
    <div style="font-size:13px">🔔 <strong>Soonest Predicted End of Life:</strong>
      <span id="eol-text" style="color:var(--abnormal);font-weight:700"></span>
    </div>
  </div>

  <!-- Mini Map -->
  <div class="card">
    <div class="card-title">🗺️ Manhole GPS Mapping</div>
    <div id="mini-map" style="height:320px;border-radius:8px"></div>
  </div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('overview');
document.getElementById('hdr-date').textContent = new Date().toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric'}).toUpperCase();

const STATUS_COLOR = {Normal:'#27ae60', Monitor:'#f39c12', Abnormal:'#e74c3c'};
const RISK_COLORS = {1:'#27ae60',2:'#2ecc71',3:'#f39c12',4:'#e67e22',5:'#e74c3c'};
const RISK_LABEL  = {1:'L',2:'L',3:'M',4:'H',5:'C'};
const RISK_CLASS  = {1:'risk-L',2:'risk-L',3:'risk-M',4:'risk-H',5:'risk-C'};

async function init() {
  const data = await apiFetch('/api/overview');
  if (!data) return;

  // KPIs
  const k = data.kpis;
  document.getElementById('kpi-manholes').textContent = k.manholes;
  document.getElementById('kpi-joints').textContent   = k.joints;
  document.getElementById('kpi-critical').textContent = k.critical;
  document.getElementById('kpi-warning').textContent  = k.warning;
  document.getElementById('kpi-normal').textContent   = k.normal;

  // Gauge
  const hi = data.route_hi;
  document.getElementById('hi-band').textContent = `${hi}% — ${data.route_hi_band}`;
  Plotly.newPlot('gauge-chart', [{
    type:'indicator', mode:'gauge+number',
    value: hi,
    gauge:{ axis:{range:[0,100]},
      bar:{color: hi>=80?'#27ae60':hi>=50?'#f39c12':'#e74c3c'},
      steps:[{range:[0,50],color:'#fdecea'},{range:[50,80],color:'#fff9e6'},{range:[80,100],color:'#e8f8f0'}] }
  }], {margin:{t:20,b:20,l:30,r:30},height:200}, {displayModeBar:false});

  // Risk Matrix
  const pts = data.risk_points || [];
  const counts = {};
  pts.forEach(p => { const k=`${p.likelihood}_${p.consequence}`; counts[k]=(counts[k]||0)+1; });
  let html = '<table class="risk-matrix"><thead><tr><th></th>';
  for(let c=1;c<=5;c++) html+=`<th>${c}</th>`;
  html+='</tr></thead><tbody>';
  for(let l=5;l>=1;l--){
    html+=`<tr><td style="font-size:11px;font-weight:600;color:var(--muted);padding:4px 6px">${l}</td>`;
    for(let c=1;c<=5;c++){
      const risk=Math.max(l,c); const cnt=counts[`${l}_${c}`]||'';
      html+=`<td class="risk-cell ${RISK_CLASS[risk]}">${cnt}</td>`;
    }
    html+='</tr>';
  }
  html+='<tr><td></td><td colspan="5" style="font-size:10px;color:var(--muted);padding-top:4px;text-align:center">Consequence →</td></tr>';
  html+='</tbody></table>';
  document.getElementById('risk-matrix-container').innerHTML = html;

  // Phase table
  const tbody = document.getElementById('phase-tbody');
  (data.phase_health||[]).forEach(p=>{
    const rc = p.risk==='LOW'?'badge-good':p.risk==='MEDIUM'?'badge-monitor':'badge-abnormal';
    tbody.innerHTML+=`<tr>
      <td><strong>${p.phase}</strong></td>
      <td>${p.health.toFixed(1)}%</td>
      <td><span class="badge ${rc}">${p.risk}</span></td>
      <td>${p.trend}</td>
    </tr>`;
  });

  // EOL Banner
  const eol = data.end_of_life;
  if(eol){
    document.getElementById('eol-banner').style.display='block';
    document.getElementById('eol-text').textContent =
      `${eol.manhole} (${eol.zone}) — ~${eol.remaining_years?.toFixed(1)||'?'} yr  HI ${eol.hi?.toFixed(1)||'?'}  ${eol.confidence||''} confidence`;
  }

  // Mini map
  const mhData = await apiFetch('/api/manholes');
  if(mhData){
    const map = L.map('mini-map').setView([12.685,101.135],12);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18}).addTo(map);
    mhData.manholes.forEach(m=>{
      if(!m.latitude||!m.longitude) return;
      const col=STATUS_COLOR[m.status]||'#27ae60';
      const icon=L.divIcon({html:`<div style="width:12px;height:12px;border-radius:50%;background:${col};border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.4)"></div>`,className:'',iconAnchor:[6,6]});
      L.marker([m.latitude,m.longitude],{icon}).bindPopup(`<b>${m.name}</b><br>${m.zone}<br>HI: ${m.health_score.toFixed(1)}%`).addTo(map);
    });
  }
}

document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

```
make web
```
Open `http://localhost:8000/pages/index.html`. Verify:
- Sidebar shows all 7 nav items, Overview is highlighted
- KPI cards render (values may be 0 without DB)
- Gauge chart appears
- Risk matrix grid appears
- Mini map shows Thailand tiles

Stop server.

- [ ] **Step 3: Commit**

```
git add web/pages/index.html
git commit -m "feat: add Overview dashboard page"
```

---

## Task 8: inspection.html — Inspection Sheet

**Files:**
- Create: `web/pages/inspection.html`

- [ ] **Step 1: Create `web/pages/inspection.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Inspection Sheet — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>⚡ Inspection Sheet</h1>
    <p>Record electrical measurements and manhole visual inspection data</p>
  </div>

  <!-- Zone + Manhole selectors -->
  <div class="card">
    <div class="grid-2">
      <div class="form-group">
        <label class="form-label">Zone</label>
        <select id="sel-zone" class="form-control" onchange="onZoneChange()"></select>
      </div>
      <div class="form-group">
        <label class="form-label">Manhole / Asset</label>
        <select id="sel-manhole" class="form-control"></select>
      </div>
    </div>
    <div class="form-group">
      <label class="form-label">Load Past Record</label>
      <select id="sel-past" class="form-control" onchange="loadPast()">
        <option value="">— select a past inspection —</option>
      </select>
    </div>
  </div>

  <!-- Tabs -->
  <div class="tab-bar">
    <button class="tab-btn active" onclick="switchTab('electrical',this)">⚡ Electrical Inspection</button>
    <button class="tab-btn" onclick="switchTab('visual',this)">📋 Manhole Visual Sheet</button>
  </div>

  <!-- Tab 1: Electrical -->
  <div id="tab-electrical" class="tab-panel active card">
    <div class="grid-2">
      <div class="form-group"><label class="form-label">Inspection Date</label><input type="date" id="f-date" class="form-control"></div>
      <div class="form-group"><label class="form-label">Cable Code</label><input type="text" id="f-cable-code" class="form-control" placeholder="e.g. XLPE 3×240"></div>
      <div class="form-group"><label class="form-label">Manufacturer Year</label><input type="text" id="f-mfg-year" class="form-control" placeholder="e.g. 2005"></div>
      <div class="form-group"><label class="form-label">Voltage Class</label>
        <select id="f-voltage" class="form-control"><option>MV</option><option>HV</option></select></div>
      <div class="form-group"><label class="form-label">Ambient Temp (°C)</label><input type="number" id="f-temp" class="form-control"></div>
      <div class="form-group"><label class="form-label">Humidity (%)</label><input type="number" id="f-humidity" class="form-control"></div>
    </div>

    <h4 style="margin:16px 0 10px;font-size:13px;color:var(--primary)">Measurements</h4>
    <div class="grid-3">
      <div class="form-group"><label class="form-label">Tan Delta (%)</label><input type="number" step="0.01" id="f-tan" class="form-control"></div>
      <div class="form-group"><label class="form-label">PD Value (pC)</label><input type="number" step="0.1" id="f-pd" class="form-control"></div>
      <div class="form-group"><label class="form-label">IR Value (MΩ)</label><input type="number" step="1" id="f-ir" class="form-control"></div>
    </div>

    <h4 style="margin:16px 0 10px;font-size:13px;color:var(--primary)">Phase Status (A / B / C)</h4>
    <table class="data-table" style="margin-bottom:16px">
      <thead><tr><th>Parameter</th><th>Phase A</th><th>Phase B</th><th>Phase C</th></tr></thead>
      <tbody>
        <tr><td>IR (Insulation Resistance)</td>
          <td><select id="f-ir-a" class="form-control" style="min-width:110px"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-ir-b" class="form-control" style="min-width:110px"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-ir-c" class="form-control" style="min-width:110px"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
        </tr>
        <tr><td>PD (Partial Discharge)</td>
          <td><select id="f-pd-a" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-pd-b" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-pd-c" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
        </tr>
        <tr><td>Sheath / Bonding Current</td>
          <td><select id="f-cur-a" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-cur-b" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-cur-c" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
        </tr>
        <tr><td>Visual Jacket</td>
          <td><select id="f-vj-a" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-vj-b" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-vj-c" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
        </tr>
        <tr><td>Link Box</td>
          <td><select id="f-lb-a" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-lb-b" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
          <td><select id="f-lb-c" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></td>
        </tr>
      </tbody>
    </table>

    <div id="save-msg" style="display:none;padding:10px;border-radius:6px;margin-bottom:12px"></div>
    <button class="btn btn-primary" onclick="saveInspection()">💾 Save Inspection</button>
  </div>

  <!-- Tab 2: Visual -->
  <div id="tab-visual" class="tab-panel card">
    <div class="grid-2">
      <div class="form-group"><label class="form-label">Manhole Type</label><input type="text" id="v-type" class="form-control"></div>
      <div class="form-group"><label class="form-label">Cable Feeder No.</label><input type="text" id="v-feeder" class="form-control"></div>
      <div class="form-group"><label class="form-label">GPS Mark</label><input type="text" id="v-gps" class="form-control"></div>
      <div class="form-group"><label class="form-label">Location</label><input type="text" id="v-loc" class="form-control"></div>
    </div>
    <h4 style="margin:12px 0 8px;font-size:13px;color:var(--primary)">Room / Structure Conditions</h4>
    <div class="grid-2">
      <div class="form-group"><label class="form-label">Room Condition</label>
        <select id="v-room" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></div>
      <div class="form-group"><label class="form-label">Structure Condition</label>
        <select id="v-struct" class="form-control"><option>Normal</option><option>Monitor</option><option>Abnormal</option></select></div>
    </div>
    <h4 style="margin:12px 0 8px;font-size:13px;color:var(--primary)">Grounding</h4>
    <div class="grid-2">
      <div class="form-group"><label class="form-label">Grounding Resistance (Ω)</label><input type="number" id="v-ground" class="form-control"></div>
    </div>
    <h4 style="margin:12px 0 8px;font-size:13px;color:var(--primary)">Sign-off</h4>
    <div class="grid-3">
      <div class="form-group"><label class="form-label">Inspected by</label><input type="text" id="v-insp" class="form-control"></div>
      <div class="form-group"><label class="form-label">Witnessed by</label><input type="text" id="v-wit" class="form-control"></div>
      <div class="form-group"><label class="form-label">Reviewed by</label><input type="text" id="v-rev" class="form-control"></div>
    </div>
  </div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('inspection');

function switchTab(id, btn) {
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
  btn.classList.add('active');
}

async function onZoneChange() {
  const zone = document.getElementById('sel-zone').value;
  const mhSel = document.getElementById('sel-manhole');
  const zd = await apiFetch('/api/manholes');
  if (!zd) return;
  const filtered = zd.manholes.filter(m => zone === 'All Zones' || m.zone === zone);
  mhSel.innerHTML = filtered.map(m => `<option value="${m.name}">${m.name}</option>`).join('');
}

async function loadPast() {
  const id = document.getElementById('sel-past').value;
  if (!id) return;
  const rec = await apiFetch(`/api/inspections/${id}`);
  if (!rec || !rec.manhole_name) return;
  const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val || ''; };
  setVal('f-date', rec.inspect_date);
  setVal('f-tan', rec.tan_delta);
  setVal('f-pd', rec.pd_value);
  setVal('f-ir', rec.ir_value);
  setVal('f-ir-a', rec.ir_status_a); setVal('f-ir-b', rec.ir_status_b); setVal('f-ir-c', rec.ir_status_c);
  setVal('f-pd-a', rec.pd_status_a); setVal('f-pd-b', rec.pd_status_b); setVal('f-pd-c', rec.pd_status_c);
  setVal('f-vj-a', rec.visual_jacket_a); setVal('f-vj-b', rec.visual_jacket_b); setVal('f-vj-c', rec.visual_jacket_c);
  setVal('f-lb-a', rec.link_box_a); setVal('f-lb-b', rec.link_box_b); setVal('f-lb-c', rec.link_box_c);
  setVal('f-cur-a', rec.current_a); setVal('f-cur-b', rec.current_b); setVal('f-cur-c', rec.current_c);
}

async function saveInspection() {
  const zone = document.getElementById('sel-zone').value;
  const manhole = document.getElementById('sel-manhole').value;
  const g = id => document.getElementById(id)?.value || '';
  const payload = {
    zone, manhole_name: manhole,
    inspect_date: g('f-date'), cable_code: g('f-cable-code'),
    mfg_year: g('f-mfg-year'), voltage_class: g('f-voltage'),
    ambient_temp: parseFloat(g('f-temp')) || null,
    humidity: parseFloat(g('f-humidity')) || null,
    tan_delta: parseFloat(g('f-tan')) || null,
    pd_value: parseFloat(g('f-pd')) || null,
    ir_value: parseFloat(g('f-ir')) || null,
    ir_status_a: g('f-ir-a'), ir_status_b: g('f-ir-b'), ir_status_c: g('f-ir-c'),
    pd_status_a: g('f-pd-a'), pd_status_b: g('f-pd-b'), pd_status_c: g('f-pd-c'),
    visual_jacket_a: g('f-vj-a'), visual_jacket_b: g('f-vj-b'), visual_jacket_c: g('f-vj-c'),
    link_box_a: g('f-lb-a'), link_box_b: g('f-lb-b'), link_box_c: g('f-lb-c'),
    current_a: g('f-cur-a'), current_b: g('f-cur-b'), current_c: g('f-cur-c'),
  };
  const res = await fetch('/api/inspections', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
  const body = await res.json();
  const msg = document.getElementById('save-msg');
  msg.style.display = 'block';
  if (body.ok) { msg.style.background = '#d4edda'; msg.style.color = '#155724'; msg.textContent = '✅ Inspection saved successfully.'; }
  else { msg.style.background = '#f8d7da'; msg.style.color = '#721c24'; msg.textContent = '❌ Could not save — no database connection.'; }
}

async function init() {
  const zd = await apiFetch('/api/zones');
  if (!zd) return;
  const zoneSel = document.getElementById('sel-zone');
  zoneSel.innerHTML = zd.zones.map(z => `<option value="${z}">${z}</option>`).join('');
  await onZoneChange();

  const insp = await apiFetch('/api/inspections');
  if (insp && insp.inspections.length) {
    const pastSel = document.getElementById('sel-past');
    insp.inspections.forEach(r => {
      pastSel.innerHTML += `<option value="${r.id}">${r.manhole_name} — ${r.inspect_date}</option>`;
    });
  }

  document.getElementById('f-date').value = new Date().toISOString().slice(0,10);
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

```
make web
```
Open `http://localhost:8000/pages/inspection.html`. Verify:
- Zone dropdown populates
- Manhole list updates when zone changes
- Tab switch between Electrical and Visual works
- Save button shows red "no database" message (expected without DB)

- [ ] **Step 3: Commit**

```
git add web/pages/inspection.html
git commit -m "feat: add Inspection Sheet page"
```

---

## Task 9: edit.html — Edit Data

**Files:**
- Create: `web/pages/edit.html`

- [ ] **Step 1: Create `web/pages/edit.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Edit Data — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>✏️ Edit Data</h1>
    <p>View, edit, and delete inspection records</p>
  </div>

  <div class="card">
    <div style="display:flex;gap:10px;align-items:center;margin-bottom:14px;flex-wrap:wrap">
      <input type="text" id="search" class="form-control" placeholder="🔍 Search manhole, zone, date..." style="max-width:300px" oninput="filterTable()">
      <button class="btn btn-secondary" onclick="exportCSV()">📥 Export CSV</button>
      <span id="row-count" style="font-size:12px;color:var(--muted);margin-left:auto"></span>
    </div>
    <div style="overflow-x:auto">
      <table class="data-table" id="insp-table">
        <thead>
          <tr>
            <th>ID</th><th>Manhole</th><th>Zone</th><th>Date</th><th>Tan δ</th><th>PD (pC)</th><th>IR (MΩ)</th><th>Status</th><th>Actions</th>
          </tr>
        </thead>
        <tbody id="insp-tbody"></tbody>
      </table>
    </div>
    <div id="no-data" style="display:none;text-align:center;padding:30px;color:var(--muted)">No inspection records found — connect a database to see data.</div>
  </div>
</main>

<!-- Delete modal -->
<div class="modal-overlay" id="del-modal">
  <div class="modal">
    <h3>Delete Inspection</h3>
    <p id="del-msg">Are you sure you want to delete this record? This cannot be undone.</p>
    <div class="modal-actions">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-danger" onclick="confirmDelete()">Delete</button>
    </div>
  </div>
</div>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('edit');

let _rows = [];
let _deleteId = null;

const STATUS_CLASS = { Normal: 'badge-normal', Monitor: 'badge-monitor', Abnormal: 'badge-abnormal' };

function renderTable(rows) {
  const tbody = document.getElementById('insp-tbody');
  tbody.innerHTML = '';
  if (!rows.length) { document.getElementById('no-data').style.display = 'block'; return; }
  document.getElementById('no-data').style.display = 'none';
  document.getElementById('row-count').textContent = `${rows.length} records`;
  rows.forEach(r => {
    const sc = STATUS_CLASS[r.overall_status] || 'badge-normal';
    tbody.innerHTML += `<tr>
      <td>${r.id||''}</td>
      <td><strong>${r.manhole_name||''}</strong></td>
      <td>${r.zone||''}</td>
      <td>${r.inspect_date||''}</td>
      <td>${r.tan_delta||'—'}</td>
      <td>${r.pd_value||'—'}</td>
      <td>${r.ir_value||'—'}</td>
      <td><span class="badge ${sc}">${r.overall_status||'Normal'}</span></td>
      <td><button class="btn btn-danger" style="padding:4px 10px;font-size:12px" onclick="askDelete(${r.id})">🗑</button></td>
    </tr>`;
  });
}

function filterTable() {
  const q = document.getElementById('search').value.toLowerCase();
  const filtered = _rows.filter(r =>
    (r.manhole_name||'').toLowerCase().includes(q) ||
    (r.zone||'').toLowerCase().includes(q) ||
    (r.inspect_date||'').includes(q)
  );
  renderTable(filtered);
}

function askDelete(id) {
  _deleteId = id;
  document.getElementById('del-msg').textContent = `Delete inspection record #${id}? This cannot be undone.`;
  document.getElementById('del-modal').classList.add('open');
}

function closeModal() { document.getElementById('del-modal').classList.remove('open'); _deleteId = null; }

async function confirmDelete() {
  if (!_deleteId) return;
  const res = await fetch(`/api/inspections/${_deleteId}`, { method: 'DELETE' });
  const body = await res.json();
  closeModal();
  if (body.ok) { _rows = _rows.filter(r => r.id != _deleteId); filterTable(); }
  else { alert('Delete failed — no database connection.'); }
}

function exportCSV() {
  if (!_rows.length) return;
  const keys = Object.keys(_rows[0]);
  const lines = [keys.join(','), ..._rows.map(r => keys.map(k => JSON.stringify(r[k]??'')).join(','))];
  const blob = new Blob([lines.join('\n')], {type:'text/csv'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = 'inspections.csv'; a.click();
}

async function init() {
  const data = await apiFetch('/api/inspections');
  if (data) { _rows = data.inspections; renderTable(_rows); }
  else { document.getElementById('no-data').style.display = 'block'; }
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

Open `http://localhost:8000/pages/edit.html`. Verify:
- "No inspection records found" message appears (no DB)
- Search box is visible
- Export CSV button is visible
- Delete modal opens/closes

- [ ] **Step 3: Commit**

```
git add web/pages/edit.html
git commit -m "feat: add Edit Data page with search, delete, CSV export"
```

---

## Task 10: map.html — Manhole GPS Mapping

**Files:**
- Create: `web/pages/map.html`

- [ ] **Step 1: Create `web/pages/map.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Manhole GPS Mapping — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" defer></script>
  <style>
    #map-wrap { display: flex; gap: 16px; height: calc(100vh - 180px); }
    #map { flex: 1; border-radius: 10px; }
    #map-sidebar { width: 260px; flex-shrink: 0; overflow-y: auto; }
  </style>
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>🗺️ Underground Cable Network Map</h1>
    <p>GPS positions of all manholes and cable routes by zone</p>
  </div>

  <div id="map-wrap">
    <div id="map"></div>
    <div id="map-sidebar">
      <div class="card" style="margin-bottom:12px">
        <div class="card-title">🔍 Find Manhole</div>
        <input type="text" id="mh-search" class="form-control" placeholder="Search by name..." oninput="filterPins()">
      </div>
      <div class="card">
        <div class="card-title">⚙️ Zone Filter</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <button class="btn btn-primary" style="padding:4px 10px;font-size:11px" onclick="setAllZones(true)">All</button>
          <button class="btn btn-secondary" style="padding:4px 10px;font-size:11px" onclick="setAllZones(false)">Clear</button>
        </div>
        <div id="zone-chips"></div>
      </div>
      <div class="card" style="margin-top:12px">
        <div class="card-title">Legend</div>
        <div style="font-size:12px;line-height:1.9">
          <span style="color:#27ae60">●</span> Normal &nbsp;
          <span style="color:#f39c12">●</span> Monitor &nbsp;
          <span style="color:#e74c3c">●</span> Abnormal
        </div>
      </div>
    </div>
  </div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('map');

const STATUS_COLOR = { Normal:'#27ae60', Monitor:'#f39c12', Abnormal:'#e74c3c' };
const ZONE_COLORS  = ['#e74c3c','#3498db','#f39c12','#9b59b6','#1abc9c','#e67e22','#34495e','#27ae60','#c0392b'];

let _map, _markers = [], _allMH = [], _activeZones = new Set();

function makePinIcon(color) {
  return L.divIcon({
    html: `<div style="width:14px;height:14px;border-radius:50%;background:${color};border:2.5px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4)"></div>`,
    className: '', iconAnchor: [7, 7]
  });
}

function buildPopup(m) {
  const col = STATUS_COLOR[m.status] || '#27ae60';
  return `<div style="font-size:12px;min-width:160px">
    <div style="font-weight:800;font-size:13px;margin-bottom:6px">${m.name}</div>
    <div><span style="background:${col};color:${m.status==='Monitor'?'#000':'#fff'};padding:2px 8px;border-radius:10px;font-size:10px;font-weight:700">${m.status}</span></div>
    <div style="margin-top:8px;line-height:1.8;color:#555">
      Zone: ${m.zone}<br>
      HI: ${m.health_score?.toFixed(1)||'—'}%<br>
      Last: ${m.last_inspected||'—'}
    </div>
  </div>`;
}

function renderPins() {
  _markers.forEach(([m, marker]) => {
    const q = document.getElementById('mh-search').value.toLowerCase();
    const inZone = _activeZones.size === 0 || _activeZones.has(m.zone);
    const inSearch = !q || m.name.toLowerCase().includes(q);
    if (inZone && inSearch) marker.addTo(_map);
    else _map.removeLayer(marker);
  });
}

function filterPins() { renderPins(); }
function setAllZones(val) {
  if (val) { _allMH.forEach(m => _activeZones.add(m.zone)); }
  else _activeZones.clear();
  document.querySelectorAll('.zone-chip').forEach(c => c.classList.toggle('btn-primary', val));
  document.querySelectorAll('.zone-chip').forEach(c => c.classList.toggle('btn-secondary', !val));
  renderPins();
}

async function init() {
  _map = L.map('map').setView([12.685, 101.135], 12);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18 }).addTo(_map);

  const data = await apiFetch('/api/manholes');
  if (!data) return;
  _allMH = data.manholes;

  const zones = [...new Set(_allMH.map(m => m.zone))].sort();
  zones.forEach(z => _activeZones.add(z));

  const chips = document.getElementById('zone-chips');
  zones.forEach((z, i) => {
    const btn = document.createElement('button');
    btn.className = 'btn btn-primary zone-chip';
    btn.style.cssText = `padding:3px 9px;font-size:11px;margin:2px;background:${ZONE_COLORS[i%ZONE_COLORS.length]}`;
    btn.textContent = z;
    btn.onclick = () => {
      if (_activeZones.has(z)) { _activeZones.delete(z); btn.classList.replace('btn-primary','btn-secondary'); btn.style.background=''; }
      else { _activeZones.add(z); btn.classList.replace('btn-secondary','btn-primary'); btn.style.background=ZONE_COLORS[i%ZONE_COLORS.length]; }
      renderPins();
    };
    chips.appendChild(btn);
  });

  // Draw route lines per zone
  const byZone = {};
  _allMH.forEach(m => { if (m.latitude && m.longitude) (byZone[m.zone] = byZone[m.zone]||[]).push([m.latitude, m.longitude]); });
  zones.forEach((z, i) => {
    if ((byZone[z]||[]).length > 1)
      L.polyline(byZone[z], { color: ZONE_COLORS[i%ZONE_COLORS.length], weight: 2, opacity: .6 }).addTo(_map);
  });

  // Place markers
  _allMH.forEach(m => {
    if (!m.latitude || !m.longitude) return;
    const col = STATUS_COLOR[m.status] || '#27ae60';
    const marker = L.marker([m.latitude, m.longitude], { icon: makePinIcon(col) }).bindPopup(buildPopup(m));
    _markers.push([m, marker]);
    marker.addTo(_map);
  });
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

Open `http://localhost:8000/pages/map.html`. Verify:
- Full-screen map loads with Thailand tiles
- Zone chips appear in sidebar
- All / Clear buttons toggle zones
- Manhole pins appear on map
- Clicking a pin shows popup with name, zone, HI, status

- [ ] **Step 3: Commit**

```
git add web/pages/map.html
git commit -m "feat: add Manhole GPS Mapping page with Leaflet and zone filters"
```

---

## Task 11: topology.html — Network Topology

**Files:**
- Create: `web/pages/topology.html`

- [ ] **Step 1: Create `web/pages/topology.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Network Topology — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
  <style>
    #topo-wrap { display: flex; gap: 16px; }
    #topo-svg-wrap { flex: 1; background: #fff; border-radius: 10px; overflow: auto; padding: 16px; box-shadow: 0 1px 4px rgba(0,0,0,.08); min-height: 500px; }
    #detail-panel { width: 240px; flex-shrink: 0; }
    svg text { font-family: 'Segoe UI', sans-serif; }
  </style>
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>🔗 Network Topology</h1>
    <p>Single-line cable route diagram — click a node for details</p>
  </div>

  <div class="card" style="margin-bottom:12px">
    <label class="form-label">Filter by Zone</label>
    <select id="zone-filter" class="form-control" style="max-width:200px" onchange="render()">
      <option value="">All Zones</option>
    </select>
  </div>

  <div id="topo-wrap">
    <div id="topo-svg-wrap"><svg id="topo-svg"></svg></div>
    <div id="detail-panel">
      <div class="card" id="node-detail" style="display:none">
        <div class="card-title">Node Detail</div>
        <div id="node-detail-content"></div>
      </div>
    </div>
  </div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('topology');

const STATUS_COLOR = { Normal:'#27ae60', Monitor:'#f39c12', Abnormal:'#e74c3c' };
let _nodes = [], _edges = [];

async function init() {
  const data = await apiFetch('/api/topology');
  if (!data) return;
  _nodes = data.nodes; _edges = data.edges;

  const zones = [...new Set(_nodes.map(n => n.zone))].sort();
  const zf = document.getElementById('zone-filter');
  zones.forEach(z => zf.innerHTML += `<option value="${z}">${z}</option>`);
  render();
}

function render() {
  const zone = document.getElementById('zone-filter').value;
  const nodes = zone ? _nodes.filter(n => n.zone === zone) : _nodes;
  const nodeIds = new Set(nodes.map(n => n.id));
  const edges = _edges.filter(e => nodeIds.has(e.from) && nodeIds.has(e.to));

  const COL = 220, ROW_H = 60, PAD = 60, W = Math.max(800, nodes.length * COL / Math.ceil(nodes.length / 5) + PAD * 2);
  const perRow = Math.ceil(Math.sqrt(nodes.length));
  const H = Math.ceil(nodes.length / perRow) * ROW_H + PAD * 2;

  const pos = {};
  nodes.forEach((n, i) => {
    const row = Math.floor(i / perRow), col = i % perRow;
    pos[n.id] = { x: PAD + col * ((W - PAD * 2) / (perRow - 1 || 1)), y: PAD + row * ROW_H };
  });

  let svg = `<svg id="topo-svg" width="${W}" height="${H}" xmlns="http://www.w3.org/2000/svg">`;

  // Edges
  edges.forEach(e => {
    const a = pos[e.from], b = pos[e.to];
    if (a && b) svg += `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#b0bec5" stroke-width="2" stroke-dasharray="4"/>`;
  });

  // Nodes
  nodes.forEach(n => {
    const p = pos[n.id];
    const col = STATUS_COLOR[n.status] || '#27ae60';
    const isSubstation = n.type === 'substation';
    const label = n.label.length > 12 ? n.label.slice(0, 11) + '…' : n.label;
    if (isSubstation) {
      svg += `<rect x="${p.x - 30}" y="${p.y - 16}" width="60" height="32" rx="4" fill="${col}" stroke="#fff" stroke-width="2" style="cursor:pointer" onclick="showDetail('${n.id}')"/>`;
    } else {
      svg += `<circle cx="${p.x}" cy="${p.y}" r="16" fill="${col}" stroke="#fff" stroke-width="2" style="cursor:pointer" onclick="showDetail('${n.id}')"/>`;
    }
    svg += `<text x="${p.x}" y="${p.y + 28}" text-anchor="middle" font-size="9" fill="#555" style="pointer-events:none">${label}</text>`;
  });
  svg += '</svg>';

  document.getElementById('topo-svg-wrap').innerHTML = svg;
}

function showDetail(id) {
  const n = _nodes.find(x => x.id === id);
  if (!n) return;
  const col = STATUS_COLOR[n.status] || '#27ae60';
  document.getElementById('node-detail').style.display = 'block';
  document.getElementById('node-detail-content').innerHTML = `
    <div style="margin-bottom:8px"><strong>${n.label}</strong></div>
    <div style="font-size:12px;line-height:2;color:#555">
      Zone: ${n.zone}<br>
      Type: ${n.type}<br>
      HI: ${n.hi?.toFixed(1)||'—'}%<br>
      Status: <span style="background:${col};color:${n.status==='Monitor'?'#000':'#fff'};padding:1px 8px;border-radius:10px;font-size:10px;font-weight:700">${n.status}</span>
    </div>`;
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

Open `http://localhost:8000/pages/topology.html`. Verify:
- Zone filter dropdown populates
- SVG diagram renders with circles (manholes) and rectangles (substations)
- Clicking a node shows detail panel on the right
- Zone filter changes the visible nodes

- [ ] **Step 3: Commit**

```
git add web/pages/topology.html
git commit -m "feat: add Network Topology SVG diagram page"
```

---

## Task 12: health-index.html — Health Index & Risk Assessment

**Files:**
- Create: `web/pages/health-index.html`

- [ ] **Step 1: Create `web/pages/health-index.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>Health Index & Risk Assessment — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js" defer></script>
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>📋 Asset Health Index & Risk Assessment</h1>
    <p>Evaluate condition scores and map assets on the standard 5×5 Risk Matrix</p>
  </div>

  <div style="display:flex;gap:10px;align-items:center;margin-bottom:16px;flex-wrap:wrap">
    <label class="form-label" style="margin:0">Zone:</label>
    <select id="zone-sel" class="form-control" style="max-width:180px" onchange="loadData()"></select>
  </div>

  <div class="grid-3">
    <!-- HI Gauge -->
    <div class="card">
      <div class="card-title">📈 Overall Health Index</div>
      <div id="hi-gauge" style="height:200px"></div>
      <div id="hi-val" style="text-align:center;font-size:28px;font-weight:800;color:var(--primary)"></div>
    </div>

    <!-- Risk Matrix -->
    <div class="card">
      <div class="card-title">⚠️ Risk Matrix (5×5)</div>
      <div id="risk-matrix"></div>
    </div>

    <!-- Component Breakdown -->
    <div class="card">
      <div class="card-title">📊 Component Health Breakdown</div>
      <div id="components"></div>
    </div>
  </div>

  <!-- Maintenance Priority -->
  <div class="card">
    <div class="card-title">🔧 Maintenance Priority (highest first)</div>
    <div id="priority-list"></div>
  </div>

  <!-- Weight Configuration -->
  <div class="card">
    <div class="card-title">⚖️ Weight Configuration</div>
    <div style="display:flex;gap:8px;margin-bottom:12px">
      <button class="btn btn-primary" id="btn-std" onclick="setWeights('standard')">Standard Weights</button>
      <button class="btn btn-secondary" id="btn-exp" onclick="setWeights('expert')">Expert Weights</button>
    </div>
    <table class="data-table" id="weight-table">
      <thead><tr><th>Component</th><th>Score</th><th>Weight (%)</th><th>Weighted</th></tr></thead>
      <tbody id="weight-tbody"></tbody>
      <tfoot><tr>
        <td colspan="2" style="font-weight:700">Weighted HI</td>
        <td id="wt-total" style="font-weight:700">100%</td>
        <td id="wt-hi" style="font-weight:700;color:var(--primary)"></td>
      </tr></tfoot>
    </table>
  </div>

  <!-- Remaining Life -->
  <div class="card">
    <div class="card-title">⏳ Predicted Remaining Life</div>
    <div style="overflow-x:auto">
      <table class="data-table">
        <thead><tr><th>Manhole</th><th>Zone</th><th>Current HI</th><th>Rate/yr</th><th>Remaining (yr)</th><th>Label</th><th>Confidence</th></tr></thead>
        <tbody id="life-tbody"></tbody>
      </table>
    </div>
  </div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('health');

const COMP_NAMES = ['Health Index based on Aging','Feeder Health Index','Cable Health Index','Joint Health Index','Manhole Health Index','Spare Part Availability Index'];
const STD_WEIGHTS = [16.67,16.67,16.67,16.67,16.67,16.65];
const EXP_WEIGHTS = [15, 20, 25, 20, 12, 8];
const RISK_CLASS  = {1:'risk-L',2:'risk-L',3:'risk-M',4:'risk-H',5:'risk-C'};
const BAND_COLOR  = {'Very Good':'#27ae60','Good':'#2ecc71','Fair':'#f39c12','Poor':'#e67e22','Very Poor':'#e74c3c'};

let _scores = [], _likes = [], _cons = [], _curWeights = [...STD_WEIGHTS];
let _riskPoints = [];

async function loadData() {
  const zone = document.getElementById('zone-sel').value || 'All Zones';
  const [hiData, rmData] = await Promise.all([
    apiFetch(`/api/health-index?zone=${encodeURIComponent(zone)}`),
    apiFetch(`/api/risk-matrix?zone=${encodeURIComponent(zone)}`),
  ]);
  if (!hiData) return;

  _scores = hiData.components.map(c => c.score);
  _likes  = hiData.components.map(c => c.likelihood);
  _cons   = hiData.components.map(c => c.consequence);
  _riskPoints = rmData?.points || [];

  const hi = hiData.route_hi;
  document.getElementById('hi-val').textContent = `${hi}%`;
  Plotly.newPlot('hi-gauge', [{
    type:'indicator', mode:'gauge+number',
    value: hi,
    gauge:{ axis:{range:[0,100]}, bar:{color: hi>=80?'#27ae60':hi>=50?'#f39c12':'#e74c3c'},
      steps:[{range:[0,50],color:'#fdecea'},{range:[50,80],color:'#fff9e6'},{range:[80,100],color:'#e8f8f0'}] }
  }], {margin:{t:20,b:10,l:30,r:30},height:200},{displayModeBar:false});

  renderRiskMatrix();
  renderComponents(hiData.components);
  renderWeights();
  renderPriority(hiData.components);
  renderLife(hiData.remaining_life||[]);
}

function renderRiskMatrix() {
  const counts = {};
  _riskPoints.forEach(p => { const k=`${p.likelihood}_${p.consequence}`; counts[k]=(counts[k]||0)+1; });
  let html='<table class="risk-matrix"><thead><tr><th></th>';
  for(let c=1;c<=5;c++) html+=`<th>${c}</th>`;
  html+='</tr></thead><tbody>';
  for(let l=5;l>=1;l--){
    html+=`<tr><td style="font-size:11px;font-weight:600;color:var(--muted);padding:4px">${l}</td>`;
    for(let c=1;c<=5;c++){
      const r=Math.max(l,c); const cnt=counts[`${l}_${c}`]||'';
      html+=`<td class="risk-cell ${RISK_CLASS[r]}">${cnt}</td>`;
    }
    html+='</tr>';
  }
  html+='</tbody></table>';
  document.getElementById('risk-matrix').innerHTML = html;
}

function renderComponents(comps) {
  const el = document.getElementById('components');
  el.innerHTML = comps.map(c => {
    const col = c.score>=80?'var(--normal)':c.score>=50?'var(--monitor)':'var(--abnormal)';
    const band = c.score>=85?'Very Good':c.score>=70?'Good':c.score>=50?'Fair':c.score>=30?'Poor':'Very Poor';
    return `<div style="margin-bottom:10px">
      <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px">
        <span>${c.name}</span>
        <span style="font-weight:700;color:${col}">${c.score.toFixed(1)}% · ${band}</span>
      </div>
      <div class="progress-bar"><div class="progress-fill" style="width:${c.score}%;background:${col}"></div></div>
    </div>`;
  }).join('');
}

function renderWeights() {
  const tbody = document.getElementById('weight-tbody');
  tbody.innerHTML = '';
  let wtTotal = 0, hiTotal = 0;
  _scores.forEach((s, i) => {
    const w = _curWeights[i];
    wtTotal += w;
    hiTotal += s * w / 100;
    tbody.innerHTML += `<tr>
      <td>${COMP_NAMES[i]}</td>
      <td>${s.toFixed(1)}</td>
      <td><input type="number" value="${w.toFixed(2)}" step="0.01" min="0" max="100" class="form-control" style="width:80px" oninput="onWeightInput(${i},this.value)"></td>
      <td>${(s*w/100).toFixed(1)}</td>
    </tr>`;
  });
  document.getElementById('wt-total').textContent = `${wtTotal.toFixed(1)}%`;
  document.getElementById('wt-hi').textContent = `${hiTotal.toFixed(1)}%`;
}

function onWeightInput(i, val) {
  _curWeights[i] = parseFloat(val)||0;
  renderWeights();
}

function setWeights(mode) {
  _curWeights = mode==='expert' ? [...EXP_WEIGHTS] : [...STD_WEIGHTS];
  document.getElementById('btn-std').className = 'btn ' + (mode==='standard'?'btn-primary':'btn-secondary');
  document.getElementById('btn-exp').className = 'btn ' + (mode==='expert'?'btn-primary':'btn-secondary');
  renderWeights();
}

function renderPriority(comps) {
  const sorted = comps.map((c,i)=>({...c,idx:i})).sort((a,b)=>(100-a.score)*a.consequence-(100-b.score)*b.consequence).reverse();
  document.getElementById('priority-list').innerHTML = sorted.map((c,rank)=>{
    const priority = ((100-c.score)*c.consequence).toFixed(0);
    const col=c.score>=80?'var(--normal)':c.score>=50?'var(--monitor)':'var(--abnormal)';
    return `<div style="display:flex;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid var(--border)">
      <div style="width:24px;height:24px;border-radius:50%;background:${col};color:${c.score<50?'#fff':'#fff'};display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12px">${rank+1}</div>
      <div style="flex:1;font-size:13px">${c.name}</div>
      <div class="progress-bar" style="flex:1"><div class="progress-fill" style="width:${Math.min(100,priority/5)}%;background:${col}"></div></div>
      <div style="font-weight:700;font-size:13px;color:${col};width:40px;text-align:right">${priority}</div>
    </div>`;
  }).join('');
}

function renderLife(life) {
  const tbody = document.getElementById('life-tbody');
  if (!life.length) { tbody.innerHTML='<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:20px">No data — connect a database to see remaining-life predictions.</td></tr>'; return; }
  tbody.innerHTML = life.slice(0,20).map(r=>{
    const yr = r.remaining_years!=null ? r.remaining_years.toFixed(1):'—';
    const col = r.remaining_years!=null&&r.remaining_years<1?'var(--abnormal)':r.remaining_years!=null&&r.remaining_years<3?'var(--monitor)':'var(--normal)';
    return `<tr>
      <td><strong>${r.manhole}</strong></td>
      <td>${r.zone||'—'}</td>
      <td>${r.current_hi?.toFixed(1)||'—'}%</td>
      <td>${r.rate_per_year?.toFixed(2)||'—'}</td>
      <td style="font-weight:700;color:${col}">${yr}</td>
      <td>${r.label||'—'}</td>
      <td>${r.confidence||'—'}</td>
    </tr>`;
  }).join('');
}

async function init() {
  const zd = await apiFetch('/api/zones');
  if (zd) {
    const sel = document.getElementById('zone-sel');
    zd.zones.forEach(z => sel.innerHTML += `<option value="${z}">${z}</option>`);
  }
  await loadData();
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

Open `http://localhost:8000/pages/health-index.html`. Verify:
- Gauge renders (0% without DB)
- Risk matrix 5×5 grid appears
- 6 component bars appear with 0% values
- Standard / Expert weight buttons toggle
- Weight inputs are editable and update the weighted HI total
- Maintenance Priority list renders in rank order
- "No data" message in remaining life table

- [ ] **Step 3: Commit**

```
git add web/pages/health-index.html
git commit -m "feat: add Health Index & Risk Assessment page"
```

---

## Task 13: 3d-route.html — 3D Route Sandbox

**Files:**
- Create: `web/pages/3d-route.html`

- [ ] **Step 1: Create `web/pages/3d-route.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>3D Route (Sandbox) — GPSC</title>
  <link rel="stylesheet" href="/static/css/main.css">
  <script src="https://unpkg.com/deck.gl@9.0.28/dist.min.js" defer></script>
  <style>
    #deck-canvas { position: absolute; top: 0; left: 0; width: 100%; height: 100%; }
    #deck-wrap { position: relative; height: calc(100vh - 200px); border-radius: 10px; overflow: hidden; background: #1a2332; }
    #tooltip { position: fixed; pointer-events: none; background: rgba(0,0,0,.8); color: #fff; padding: 8px 12px; border-radius: 6px; font-size: 12px; display: none; z-index: 500; }
  </style>
</head>
<body>
<div id="global-spinner"></div>
<div id="sidebar"></div>
<main class="main-content">
  <div class="page-header">
    <h1>🗽 3D Route (Sandbox)</h1>
    <p>Each manhole is a 3D column — height and color indicate condition. Drag to tilt, scroll to zoom.</p>
  </div>

  <div class="card" style="margin-bottom:12px;display:flex;gap:20px;align-items:center;flex-wrap:wrap">
    <div>
      <label class="form-label">Height scale</label>
      <input type="range" id="height-scale" min="100" max="5000" value="1000" style="width:140px" oninput="redraw()">
    </div>
    <div>
      <label class="form-label">Radius (m)</label>
      <input type="range" id="radius" min="20" max="200" value="60" style="width:140px" oninput="redraw()">
    </div>
    <div style="font-size:12px;color:var(--muted)">
      🟢 Good (HI≥70) &nbsp; 🟡 Fair (50–70) &nbsp; 🔴 Poor (&lt;50)
    </div>
  </div>

  <div id="deck-wrap">
    <canvas id="deck-canvas"></canvas>
  </div>
  <div id="tooltip"></div>
</main>

<script src="/static/js/nav.js"></script>
<script src="/static/js/api.js"></script>
<script>
nav.init('3d');

let _deckgl, _data = [];

function hiColor(hi) {
  if (hi >= 70) return [39, 174, 96, 200];
  if (hi >= 50) return [243, 156, 18, 200];
  return [231, 76, 60, 200];
}

function redraw() {
  if (!_deckgl || !_data.length) return;
  const hs = parseInt(document.getElementById('height-scale').value);
  const radius = parseInt(document.getElementById('radius').value);

  const layer = new deck.ColumnLayer({
    id: 'manholes',
    data: _data,
    diskResolution: 12,
    radius: radius,
    extruded: true,
    pickable: true,
    getPosition: d => [d.longitude, d.latitude],
    getElevation: d => Math.max(10, d.health_score * hs / 100),
    getFillColor: d => hiColor(d.health_score),
    onHover: ({object, x, y}) => {
      const tt = document.getElementById('tooltip');
      if (object) {
        tt.style.display = 'block';
        tt.style.left = x + 14 + 'px';
        tt.style.top  = y + 'px';
        tt.innerHTML = `<strong>${object.name}</strong><br>${object.zone}<br>HI: ${object.health_score.toFixed(1)}%<br>${object.status}`;
      } else {
        tt.style.display = 'none';
      }
    },
  });

  _deckgl.setProps({ layers: [layer] });
}

async function init() {
  const data = await apiFetch('/api/manholes');
  if (!data) return;
  _data = data.manholes.filter(m => m.latitude && m.longitude && m.health_score >= 0);

  const center = _data.length
    ? [_data.reduce((s,m)=>s+m.longitude,0)/_data.length, _data.reduce((s,m)=>s+m.latitude,0)/_data.length]
    : [101.135, 12.685];

  _deckgl = new deck.DeckGL({
    canvas: 'deck-canvas',
    initialViewState: { longitude: center[0], latitude: center[1], zoom: 13, pitch: 45, bearing: -15 },
    controller: true,
    layers: [],
  });

  redraw();
}
document.addEventListener('DOMContentLoaded', init);
</script>
</body>
</html>
```

- [ ] **Step 2: Verify in browser**

Open `http://localhost:8000/pages/3d-route.html`. Verify:
- Dark canvas appears with tilt controls
- Height scale and radius sliders are visible
- With demo data: columns appear (all at 0 height initially without DB)
- Drag rotates the view; scroll zooms

- [ ] **Step 3: Final full test — run all tests**

```
cd code && ..\\.venv\\Scripts\\python -m pytest tests/ analysis/tests/ -v
```
Expected: all tests pass (existing 55 + new API tests)

- [ ] **Step 4: Commit**

```
git add web/pages/3d-route.html
git commit -m "feat: add 3D Route Sandbox page with Deck.gl"
```

---

## Post-Build Smoke Test

After all tasks complete, run the full smoke test:

```
make web
```

Open each page and verify:

| Page | URL | Check |
|---|---|---|
| Overview | `/pages/index.html` | KPI cards, gauge, risk matrix, mini-map all render |
| Inspection | `/pages/inspection.html` | Zone + manhole dropdowns populate, tab switch works |
| Edit Data | `/pages/edit.html` | Table renders (empty without DB), search works |
| GPS Map | `/pages/map.html` | Leaflet map loads, zone chips appear, pins visible |
| Topology | `/pages/topology.html` | SVG nodes + edges render, click shows detail panel |
| Health Index | `/pages/health-index.html` | Gauge + 6 component bars + weight table render |
| 3D Route | `/pages/3d-route.html` | Deck.gl canvas loads, sliders visible |
| All pages | sidebar | "GPSC" logo, 7 nav items, correct item highlighted |
