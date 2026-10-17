"""FastAPI: POST ~10ms via BackgroundTasks+Executor, poll /status, preview /results, download /download.
X-API-Key auth. 400 validation, 404 unknown job, 409 not finished, 429 rate-limit.
SearchInfo + file retention (24h) + startup cleanup.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

if sys.platform == "win32":
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from app import config
from app.models import FlightSearchRequest
from app.services.jobs import cleanup_old_files, jobs, submit_job, search_flights_direct

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# Simple per-minute rate limiter for POST /search (overridable for tests).
_rate_hits: list[float] = []


def _check_rate():
    limit = int(os.getenv("RATE_LIMIT_PER_MINUTE", str(config.RATE_LIMIT_PER_MINUTE)))
    now = time.time()
    global _rate_hits
    _rate_hits = [h for h in _rate_hits if now - h < 60]
    if len(_rate_hits) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again later.")
    _rate_hits.append(now)


def require_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    if x_api_key != config.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid X-API-Key.")
    return x_api_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    removed = cleanup_old_files()
    log.info("Startup cleanup: removed %d stale files.", removed)
    yield


app = FastAPI(title="Google Flights Scraper API", lifespan=lifespan)
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def index():
    idx = STATIC_DIR / "index.html"
    if idx.exists():
        return HTMLResponse(idx.read_text(encoding="utf-8"))
    return {"ok": True, "docs": "/docs"}


@app.post("/search")
@app.post("/flights")
async def start_search(
    payload: dict,
    response: Response,
    background: BackgroundTasks,
    async_mode: bool = Query(default=False),
    _k: str = Depends(require_key)
):
    """Single API endpoint for flight search. Returns complete flight results directly.
    Pass ?async_mode=true or {'async_mode': true} for background queued execution (202).
    """
    _check_rate()
    is_async = async_mode or bool(payload.get("async") or payload.get("async_mode"))
    clean_payload = {k: v for k, v in payload.items() if k not in ("async", "async_mode")}
    try:
        req = FlightSearchRequest(**clean_payload)
    except ValidationError as e:
        safe = []
        for err in e.errors(include_url=False):
            safe.append({k: (str(v) if k in ("ctx", "input") else v) for k, v in err.items()})
        raise HTTPException(status_code=400, detail=safe)

    if is_async:
        # Background queue flow
        job_id = submit_job(req)
        background.add_task(lambda: None)
        response.status_code = 202
        return {"job_id": job_id, "status": "queued"}

    # Single API endpoint direct execution: returns all flights immediately
    try:
        result = await search_flights_direct(req)
        response.status_code = 200
        return result
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        log.error("Direct flight search failed: %s\n%s", e, tb)
        raise HTTPException(status_code=500, detail=f"Flight search failed: {tb}")


@app.get("/search")
@app.get("/flights")
async def search_flights_get(
    response: Response,
    departure: str | None = Query(default=None),
    destination: str | None = Query(default=None),
    outbound_date: str | None = Query(default=None),
    return_date: str | None = Query(default=None),
    trip_type: str = Query(default="one-way"),
    cabin_class: str = Query(default="economy"),
    adults: int = Query(default=1, ge=1, le=9),
    children: int = Query(default=0, ge=0, le=8),
    infants: int = Query(default=0, ge=0, le=4),
    currency: str = Query(default="USD"),
    stops: str = Query(default="any"),
    max_results: int = Query(default=50, ge=1, le=500),
    force_fresh: bool = Query(default=False),
    async_mode: bool = Query(default=False),
    _k: str = Depends(require_key),
):
    """Single API GET endpoint: search flights directly via URL query parameters."""
    _check_rate()
    data = {
        "departure": departure,
        "destination": destination,
        "outbound_date": outbound_date,
        "return_date": return_date,
        "trip_type": trip_type,
        "cabin_class": cabin_class,
        "adults": adults,
        "children": children,
        "infants": infants,
        "currency": currency,
        "stops": stops,
        "max_results": max_results,
        "force_fresh": force_fresh,
    }
    try:
        req = FlightSearchRequest(**data)
    except ValidationError as e:
        safe = []
        for err in e.errors(include_url=False):
            safe.append({k: (str(v) if k in ("ctx", "input") else v) for k, v in err.items()})
        raise HTTPException(status_code=400, detail=safe)

    if async_mode:
        job_id = submit_job(req)
        response.status_code = 202
        return {"job_id": job_id, "status": "queued"}

    try:
        result = await search_flights_direct(req)
        response.status_code = 200
        return result
    except Exception as e:
        log.exception("Direct GET flight search failed")
        raise HTTPException(status_code=500, detail=f"Flight search failed: {e}")


@app.get("/status/{job_id}")
async def job_status(job_id: str, _k: str = Depends(require_key)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Unknown job.")
    return {
        "job_id": job_id, "status": job["status"], "note": job.get("note", ""),
        "total_available": job.get("total_available", 0),
        "returned": len(job.get("flights", [])),
        "error": job.get("error"),
        "cached": job.get("cached", False),
        "scraped_at": job.get("scraped_at"),
    }


@app.get("/results/{job_id}")
async def job_results(job_id: str, limit: int = Query(default=20, ge=1, le=200),
                      offset: int = Query(default=0, ge=0), _k: str = Depends(require_key)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Unknown job.")
    if job["status"] != "done":
        raise HTTPException(status_code=409, detail=f"Job not finished (status={job['status']}).")
    flights = job["flights"][offset: offset + limit]
    return {"job_id": job_id, "total": len(job["flights"]), "flights": flights, "note": job.get("note", "")}


@app.get("/download/{job_id}")
async def job_download(job_id: str, _k: str = Depends(require_key)):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Unknown job.")
    if job["status"] != "done":
        raise HTTPException(status_code=409, detail="Job not finished.")
    fpath = job.get("file_path")
    if not fpath or not Path(fpath).exists():
        raise HTTPException(status_code=404, detail="File expired or missing.")
    return FileResponse(fpath, filename=Path(fpath).name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/airports/suggest")
async def airports_suggest(q: str = Query(default="", min_length=1, max_length=40),
                           limit: int = Query(default=8, ge=1, le=20),
                           _k: str = Depends(require_key)):
    from app.data.airports import suggest
    return {"query": q, "results": suggest(q, limit)}
