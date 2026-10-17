"""Central config. All tunables via env so tests can override."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from project root (if present) so env vars like
# USE_PLAYWRIGHT_SOURCE actually take effect without manual export.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path, override=False)  # override=False: explicit env vars win

MAX_CONCURRENT_SLOTS = 14  # JOB_WORKERS x TAB_CONCURRENCY must stay <= 14 (~500MB browser + ~125MB/tab)

JOB_WORKERS = int(os.getenv("JOB_WORKERS", "3"))
TAB_CONCURRENCY = int(os.getenv("TAB_CONCURRENCY", "4"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
SCRAPE_RETRIES = int(os.getenv("SCRAPE_RETRIES", "3"))
SCRAPE_BACKOFFS = [1, 2, 4, 8, 15, 30]
# Flight prices change every few minutes — cached results go stale fast.
# Default 10 min (600s) so repeat searches stay cheap but prices stay fresh.
# Airport/IATA data (static) keeps its own 6h TTL in iata_resolver.
# Set CACHE_TTL_SECONDS=0 to disable flight cache entirely.
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "600"))
FILE_RETENTION_HOURS = int(os.getenv("FILE_RETENTION_HOURS", "24"))
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./outputs")
API_KEY = os.getenv("API_KEY", "dev-key-123")
USE_PLAYWRIGHT_SOURCE = os.getenv("USE_PLAYWRIGHT_SOURCE", "0") == "1"
HEADLESS = os.getenv("HEADLESS", "true").lower() not in ("0", "false", "no")


def _effective_concurrency(workers: int | None = None, tabs: int | None = None) -> tuple[int, int]:
    """Clamp JOB_WORKERS x TAB_CONCURRENCY <= 14. Returns (workers, tabs). Logs clamping."""
    import logging

    w = workers if workers is not None else JOB_WORKERS
    t = tabs if tabs is not None else TAB_CONCURRENCY
    w = max(1, w)
    t = max(1, t)
    if w * t > MAX_CONCURRENT_SLOTS:
        # Prefer keeping workers, shrink tabs.
        new_t = max(1, MAX_CONCURRENT_SLOTS // w)
        logging.warning(
            "Clamping concurrency: workers=%d tabs=%d (%d slots) > %d. Using tabs=%d.",
            w, t, w * t, MAX_CONCURRENT_SLOTS, new_t,
        )
        t = new_t
        if w * t > MAX_CONCURRENT_SLOTS:  # workers themselves too high
            new_w = max(1, MAX_CONCURRENT_SLOTS // t)
            logging.warning("Clamping workers %d -> %d.", w, new_w)
            w = new_w
    return w, t
