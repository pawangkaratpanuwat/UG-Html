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
