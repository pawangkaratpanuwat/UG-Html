import os, sys
from pathlib import Path
from fastapi import FastAPI, Body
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
