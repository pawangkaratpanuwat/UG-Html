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


def test_manholes_returns_list():
    r = client.get("/api/manholes")
    assert r.status_code == 200
    body = r.json()
    assert "manholes" in body
    assert isinstance(body["manholes"], list)


def test_manholes_shape():
    r = client.get("/api/manholes")
    items = r.json()["manholes"]
    assert len(items) > 0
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
    assert isinstance(body["edges"], list)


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


def test_health_index_shape():
    r = client.get("/api/health-index")
    assert r.status_code == 200
    body = r.json()
    assert "components" in body
    assert "route_hi" in body
    assert "remaining_life" in body
    assert "total_assets" in body
    assert isinstance(body["components"], list)


def test_risk_matrix_shape():
    r = client.get("/api/risk-matrix")
    assert r.status_code == 200
    body = r.json()
    assert "points" in body
    assert isinstance(body["points"], list)
