"""IATA validation + airport autocomplete with multi-source fallback.

Lesson 10: OSM mirrors 500 -> 4 mirrors x 3 retries + cache only non-empty (6h TTL), never cache [].
Same pattern here for airport lookup.
"""
from __future__ import annotations

import logging
import time

import httpx

log = logging.getLogger(__name__)

# Small built-in DB covers common codes offline.
LOCAL_IATA = {
    "BOM": "Mumbai Chhatrapati Shivaji", "DEL": "Delhi Indira Gandhi", "BLR": "Bengaluru",
    "MAA": "Chennai", "CCU": "Kolkata", "HYD": "Hyderabad", "DXB": "Dubai",
    "JFK": "New York JFK", "LHR": "London Heathrow", "SIN": "Singapore Changi",
    "DOH": "Doha Hamad", "AUH": "Abu Dhabi", "CDG": "Paris CDG", "FRA": "Frankfurt",
}

MIRRORS = [
    "https://raw.githubusercontent.com/mwgg/Airports/master/airports.json",
    "https://cdn.jsdelivr.net/gh/mwgg/Airports@master/airports.json",
    "https://unpkg.com/airports-json@1.0.0/airports.json",
    "https://datahub.io/core/airport-codes/r/airport-codes.json",
]

_cache: dict[str, tuple[float, str]] = {}
TTL = 6 * 3600


def _get_cached(code: str) -> str | None:
    hit = _cache.get(code)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    return None


def _set_cached(code: str, name: str) -> None:
    if name:  # never cache empty
        _cache[code] = (time.time(), name)


def resolve_iata(code: str, client: httpx.Client | None = None) -> str | None:
    """Resolve IATA -> airport name. Local first, then 4 mirrors x up to 3 tries each."""
    code = code.strip().upper()
    if code in LOCAL_IATA:
        return LOCAL_IATA[code]
    cached = _get_cached(code)
    if cached:
        return cached
    own = client or httpx.Client(timeout=8)
    close = client is None
    try:
        for mirror in MIRRORS:
            for attempt in range(3):
                try:
                    r = own.get(mirror)
                    if r.status_code != 200:
                        continue
                    # Best-effort parse; formats differ per mirror.
                    try:
                        data = r.json()
                    except Exception:
                        continue
                    name = _extract(data, code)
                    if name:
                        _set_cached(code, name)
                        return name
                    break  # parsed OK but code absent -> try next mirror, don't retry same
                except Exception as e:
                    log.warning("IATA mirror %s attempt %d failed: %s", mirror, attempt, e)
                    time.sleep(0.5 * (attempt + 1))
    finally:
        if close:
            own.close()
    return None  # never cache []


def _extract(data, code: str) -> str | None:
    try:
        if isinstance(data, dict):
            for k, v in data.items():
                if str(k).upper() == code and isinstance(v, dict):
                    return v.get("name")
                if isinstance(v, dict) and str(v.get("iata", "")).upper() == code:
                    return v.get("name")
        elif isinstance(data, list):
            for row in data:
                if isinstance(row, dict) and str(row.get("iata_code", row.get("iata", ""))).upper() == code:
                    return row.get("name", row.get("airport"))
    except Exception:
        return None
    return None
