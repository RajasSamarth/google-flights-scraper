"""API tests use SyntheticDataSource only (fast). Live (USE_PLAYWRIGHT_SOURCE=1) needs explicit permission."""
import os

os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"
os.environ["API_KEY"] = "dev-key-123"
os.environ["USE_PLAYWRIGHT_SOURCE"] = "0"  # tests always use SyntheticDataSource

import time

from fastapi.testclient import TestClient

from app.main import app

H = {"X-API-Key": "dev-key-123"}
PAYLOAD = {
    "departure": "BOM", "destination": "DEL", "outbound_date": "2026-12-01",
    "trip_type": "one-way", "adults": 1, "cabin_class": "economy",
    "currency": "INR", "max_results": 20,
}


def _wait_done(c: TestClient, jid: str, timeout: float = 20.0):
    for _ in range(int(timeout * 5)):
        r = c.get(f"/status/{jid}", headers=H)
        assert r.status_code == 200
        if r.json()["status"] == "done":
            return r.json()
        assert r.json()["status"] in ("queued", "running"), r.json()
        time.sleep(0.2)
    raise AssertionError("job did not finish in time")


def test_single_endpoint_post_search():
    """Verify single API endpoint returns all flights directly in 1 POST call."""
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    r = c.post("/search", json=PAYLOAD, headers=H)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "done"
    assert "flights" in data
    assert len(data["flights"]) > 0
    assert data["total"] > 0
    assert "download_url" in data


def test_single_endpoint_get_search():
    """Verify single API endpoint works directly via 1 GET call with query params."""
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    r = c.get("/search?departure=BOM&destination=DEL&outbound_date=2026-12-01&currency=INR&max_results=10", headers=H)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "done"
    assert "flights" in data
    assert len(data["flights"]) > 0


def test_search_async_mode_and_full_flow():
    """Verify background async mode (202 -> status -> results -> download) when async_mode=True."""
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    t0 = time.time()
    r = c.post("/search?async_mode=true", json=PAYLOAD, headers=H)
    dt_ms = (time.time() - t0) * 1000
    assert r.status_code == 202, r.text
    assert dt_ms < 2000, f"POST should return fast, took {dt_ms:.0f}ms"
    jid = r.json()["job_id"]
    st = _wait_done(c, jid)
    assert st["returned"] > 0
    rv = c.get(f"/results/{jid}?limit=5", headers=H)
    assert rv.status_code == 200
    assert len(rv.json()["flights"]) <= 5
    dl = c.get(f"/download/{jid}", headers=H)
    assert dl.status_code == 200
    assert dl.headers["content-type"].startswith("application/vnd.openxml")


def test_validation_400():
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    r = c.post("/search", json={"departure": "XX", "destination": "DEL"}, headers=H)
    assert r.status_code == 400


def test_404_and_409():
    from app.main import _rate_hits
    _rate_hits.clear()
    c = TestClient(app)
    assert c.get("/status/nope", headers=H).status_code == 404
    r = c.post("/search?async_mode=true", json=PAYLOAD, headers=H)
    jid = r.json()["job_id"]
    # Immediately previewing may 409 (not finished) — both 409 and 200 acceptable; pin behavior:
    rv = c.get(f"/results/{jid}", headers=H)
    assert rv.status_code in (200, 409)


def test_auth_401():
    c = TestClient(app)
    assert c.post("/search", json=PAYLOAD).status_code in (401, 422)
    assert c.get("/status/x", headers={"X-API-Key": "wrong"}).status_code == 401
