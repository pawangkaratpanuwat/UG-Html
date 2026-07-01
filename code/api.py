import os, sys
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "analysis"))
import db
import zone_data
import analysis.health_index as _hix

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


def _demo_manholes():
    df = zone_data.get_default_manholes_df()
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "name": str(r.get("Name", "")),
            "zone": str(r.get("Zone", "")),
            "feeder": "",
            "phase": "",
            "latitude": float(r.get("Latitude") or 0.0),
            "longitude": float(r.get("Longitude") or 0.0),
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


_STATUS_COLOR = {"Normal": "#27ae60", "Monitor": "#f39c12", "Abnormal": "#e74c3c"}
_RISK_LABEL = {1: "LOW", 2: "LOW", 3: "MEDIUM", 4: "HIGH", 5: "CRITICAL"}

PHASE_RISK_THRESHOLDS = {"CRITICAL": 5, "HIGH": 4, "MEDIUM": 3, "LOW": 2}

_COMPONENT_NAMES = [
    "Health Index based on Aging",
    "Feeder Health Index",
    "Cable Health Index",
    "Joint Health Index",
    "Manhole Health Index",
    "Spare Part Availability Index",
]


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
            is_mh = nid.startswith("MH-")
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
    scores = (result.get("scores") or []) + [0.0] * 6
    likes = (result.get("likelihood") or []) + [1] * 6
    cons = (result.get("consequence") or []) + [3] * 6
    remarks = (result.get("remarks") or []) + [""] * 6
    scores = scores[:6]
    likes = likes[:6]
    cons = cons[:6]
    remarks = remarks[:6]
    components = [
        {"name": _COMPONENT_NAMES[i], "score": scores[i], "likelihood": likes[i],
         "consequence": cons[i], "remark": remarks[i]}
        for i in range(6)
    ]
    route_hi = round(sum(scores) / 6, 1)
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
