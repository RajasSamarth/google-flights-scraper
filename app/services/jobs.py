"""Job store: uuid, queued/running/done/failed, ThreadPoolExecutor (never block loop),
file retention 24h + startup cleanup."""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from app import config
from app.adapters.flights_source import PlaywrightFlightsSource, SyntheticDataSource
from app.models import FlightRecord, FlightSearchRequest, SearchInfo
from app.services import collector as col
from app.services.exporter import build_filename, export_excel

log = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = None
jobs: dict[str, dict] = {}


def get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        w, _ = config._effective_concurrency()
        _executor = ThreadPoolExecutor(max_workers=w, thread_name_prefix="flights-job")
        log.info("Job executor started with %d workers", w)
    return _executor


def create_job(req: FlightSearchRequest) -> str:
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {
        "job_id": job_id, "status": "queued", "params": req.model_dump(),
        "flights": [], "total_available": 0, "note": "",
        "file_path": None, "error": None, "created_at": time.time(),
    }
    return job_id


async def execute_search(job_id: str, req: FlightSearchRequest) -> dict:
    """Core search logic: scrapes or uses synthetic source, saves Excel, and returns results."""
    job = jobs[job_id]
    job["status"] = "running"
    try:
        # Read at runtime (not import-time) so test env overrides always work.
        use_pw = os.getenv("USE_PLAYWRIGHT_SOURCE", "0") == "1"
        if use_pw:
            source: object = PlaywrightFlightsSource(headless=config.HEADLESS)
        else:
            source = SyntheticDataSource(total_available=87)
        records, meta = await col.collect(req, source)  # type: ignore[arg-type]
        legs = req.effective_legs()
        scraped_at = datetime.now().isoformat(timespec="seconds")
        total_avail = meta.get("total_available", len(records))
        note = col.partial_note(records, total_avail)
        if meta.get("filter_warning"):
            note = f"{note} | {meta['filter_warning']}"
        info = SearchInfo(
            query=f"{req.trip_type.value} {req.cabin_class.value}",
            legs=legs, trip_type=req.trip_type.value, cabin_class=req.cabin_class.value,
            passengers=f"{req.adults}A/{req.children}C/{req.infants}I",
            currency=req.currency, total_available=total_avail,
            returned=len(records), partial_note=note,
            scraped_at=scraped_at,
        )
        outdir = Path(config.OUTPUT_DIR)
        outdir.mkdir(parents=True, exist_ok=True)
        fname = build_filename(legs)
        fpath = str(outdir / f"{job_id}_{fname}")
        export_excel(fpath, records, info)
        flights_dump = [r.model_dump() for r in records]
        result = {
            "job_id": job_id,
            "status": "done",
            "total": len(records),
            "total_available": total_avail,
            "returned": len(records),
            "note": note,
            "file_path": fpath,
            "download_url": f"/download/{job_id}",
            "cached": bool(meta.get("cached", False)),
            "raw_total": int(meta.get("raw_total", 0) or 0),
            "price_stats": meta.get("price_stats"),
            "filter_warning": meta.get("filter_warning"),
            "scraped_at": scraped_at,
            "flights": flights_dump,
        }
        job.update(result)
        return result
    except Exception as e:
        log.exception("Job %s failed", job_id)
        job.update({"status": "failed", "error": str(e)})
        raise


def _run_search_sync(job_id: str, req: FlightSearchRequest) -> dict:
    """Run search synchronously in a worker thread with ProactorEventLoop on Windows."""
    if os.name == "nt":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    return asyncio.run(execute_search(job_id, req))


async def search_flights_direct(req: FlightSearchRequest) -> dict:
    """Execute search directly and return full flight results synchronously in one call.
    Runs in a worker thread so Windows uses ProactorEventLoop for Playwright subprocesses.
    """
    job_id = create_job(req)
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(get_executor(), _run_search_sync, job_id, req)


def _run_job_sync(job_id: str, req: FlightSearchRequest) -> None:
    """Runs in worker thread for background task queue."""
    try:
        _run_search_sync(job_id, req)
    except Exception:
        pass


def submit_job(req: FlightSearchRequest) -> str:
    job_id = create_job(req)
    get_executor().submit(_run_job_sync, job_id, req)
    return job_id


def cleanup_old_files(max_age_hours: int | None = None) -> int:
    max_age = (max_age_hours or config.FILE_RETENTION_HOURS) * 3600
    outdir = Path(config.OUTPUT_DIR)
    if not outdir.exists():
        return 0
    now = time.time()
    removed = 0
    for f in outdir.glob("*.xlsx"):
        try:
            if now - f.stat().st_mtime > max_age:
                f.unlink()
                removed += 1
        except OSError:
            pass
    # Drop old job entries too.
    for jid in [k for k, j in jobs.items() if now - j.get("created_at", now) > max_age]:
        jobs.pop(jid, None)
    return removed
