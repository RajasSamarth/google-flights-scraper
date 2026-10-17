"""Airport suggest tests (offline index, no network)."""
from fastapi.testclient import TestClient

from app.data.airports import suggest
from app.main import app

H = {"X-API-Key": "dev-key-123"}


def test_suggest_by_city_prefix():
    res = suggest("mum", 8)
    assert res and res[0]["code"] == "BOM"


def test_suggest_by_code_prefix():
    res = suggest("del", 8)
    assert any(a["code"] == "DEL" for a in res)


def test_suggest_nag():
    res = suggest("nag", 8)
    assert any(a["code"] == "NAG" for a in res)


def test_suggest_endpoint():
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    r = c.get("/airports/suggest?q=mum&limit=5", headers=H)
    assert r.status_code == 200
    assert r.json()["results"][0]["code"] == "BOM"
    assert c.get("/airports/suggest?q=mum").status_code == 401  # auth required
