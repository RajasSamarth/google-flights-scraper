"""Collector: fan-out per leg/feed to exhaustion, then merge/dedupe/slice AFTER.

Lessons applied:
1. Separate feeds (top/other/legs) each scraped to exhaustion, merged after.
2. Dedupe key=(airline+flight_no+dep_time+arr_time+date), never airline+route.
3. Enrich via own-tab (source.enrich) with Semaphore, no click choreography.
5. Cache (route+date+class+pax)+legs_exhausted, reuse only if fresh AND complete.
7. 429/bot-block: per-minute throttle + backoff [1,2,4,8,15,30]+jitter, 3 retries scrape-level.
8. Optional post-scrape filters (airline/price/duration/departure window), applied
   after merge+dedupe and before slicing.
"""
from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from datetime import datetime

from app import config
from app.adapters.flights_source import BusinessDataSource
from app.models import FlightRecord, FlightSearchRequest
from app.services.cleaner import clean_all

log = logging.getLogger(__name__)

_cache: dict[str, tuple[float, list[FlightRecord], bool]] = {}  # key -> (ts, records, legs_exhausted)


def cache_key(req: FlightSearchRequest) -> str:
    legs = "+".join(f"{l.origin}-{l.destination}@{l.date}" for l in req.effective_legs())
    pax = f"{req.adults}A{req.children}C{req.infants}I"
    airlines = ",".join(sorted(a.strip().lower() for a in req.airlines)) if req.airlines else ""
    filters = "|".join([
        airlines,
        "" if req.max_price is None else str(req.max_price),
        "" if req.max_price_per_person is None else str(req.max_price_per_person),
        "" if req.max_duration_minutes is None else str(req.max_duration_minutes),
        req.departure_time_from or "",
        req.departure_time_to or "",
    ])
    return f"{legs}|{req.cabin_class.value}|{pax}|{req.currency}|{req.stops}|{filters}"


def cache_get(key: str) -> list[FlightRecord] | None:
    if config.CACHE_TTL_SECONDS <= 0:
        return None  # caching disabled
    hit = _cache.get(key)
    if not hit:
        return None
    ts, recs, exhausted = hit
    if time.time() - ts > config.CACHE_TTL_SECONDS:
        return None
    if not exhausted:  # Lesson 5: reuse only if fresh AND complete
        return None
    return recs


def cache_set(key: str, recs: list[FlightRecord], exhausted: bool) -> None:
    if config.CACHE_TTL_SECONDS <= 0:
        return
    if exhausted:  # Lesson 5/10: cache only complete, never poison with partial
        _cache[key] = (time.time(), list(recs), exhausted)


_CLOCK_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*(AM|PM)?$", re.I)


def parse_clock(value: str | None) -> int | None:
    """Parse '14:30', '2:30 PM' or '11:15 AM' into minutes since midnight."""
    if not value:
        return None
    # Google uses regular, narrow no-break and no-break spaces in times.
    cleaned = re.sub(r"[\s\u202f\u00a0]+", " ", str(value)).strip().upper()
    m = _CLOCK_RE.match(cleaned)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    elif ampm == "AM" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _time_key(value: str | None) -> tuple[bool, int]:
    minutes = parse_clock(value)
    return (minutes is None, minutes or 0)


def sort_records(records: list[FlightRecord], sort_by: str) -> list[FlightRecord]:
    """Order results for presentation; unknown values keep Google's order."""
    if sort_by == "price":
        return sorted(records, key=lambda r: (r.price is None, r.price or 0.0))
    if sort_by == "duration":
        return sorted(records, key=lambda r: (r.duration_min is None, r.duration_min or 0))
    if sort_by == "departure":
        return sorted(records, key=lambda r: _time_key(r.dep_time))
    if sort_by == "arrival":
        return sorted(records, key=lambda r: _time_key(r.arr_time))
    return records


def apply_filters(records: list[FlightRecord], req: FlightSearchRequest) -> list[FlightRecord]:
    """Apply optional post-scrape filters after merge/dedupe, before slicing."""
    out = records

    if req.airlines:
        wanted = [a.strip().lower() for a in req.airlines if a and a.strip()]
        if wanted:
            out = [r for r in out if any(w in (r.airline or "").lower() for w in wanted)]

    if req.max_price is not None:
        out = [r for r in out if r.price is not None and r.price <= req.max_price]

    if req.max_price_per_person is not None:
        passengers = max(1, req.adults + req.children + req.infants)
        out = [
            r for r in out
            if r.price is not None and (r.price / passengers) <= req.max_price_per_person
        ]

    if req.max_duration_minutes is not None:
        out = [
            r for r in out
            if r.duration_min is not None and r.duration_min <= req.max_duration_minutes
        ]

    start = parse_clock(req.departure_time_from)
    end = parse_clock(req.departure_time_to)
    if start is not None or end is not None:
        kept: list[FlightRecord] = []
        for r in out:
            dep = parse_clock(r.dep_time)
            if dep is None:
                continue
            if start is not None and dep < start:
                continue
            if end is not None and dep > end:
                continue
            kept.append(r)
        out = kept

    return out


class Throttle:
    """Per-minute throttle (default 30/min)."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self._hits: list[float] = []
        self._lock = asyncio.Lock()

    async def wait(self):
        async with self._lock:
            now = time.time()
            window = 60.0
            self._hits = [h for h in self._hits if now - h < window]
            if len(self._hits) >= self.per_minute:
                sleep_s = window - (now - self._hits[0]) + 0.05
                log.warning("Throttle: %d/min reached, sleeping %.1fs", self.per_minute, sleep_s)
                await asyncio.sleep(max(0, sleep_s))
            self._hits.append(time.time())


_throttle = Throttle(config.RATE_LIMIT_PER_MINUTE)


async def _scrape_leg_with_retry(source: BusinessDataSource, leg, params: dict):
    """Scrape-level retries only (3). Tab-level enrich has 0 retries."""
    backoffs = config.SCRAPE_BACKOFFS
    last: Exception | None = None
    for attempt in range(config.SCRAPE_RETRIES + 1):
        try:
            await _throttle.wait()
            recs, meta = await source.search_leg(leg, params)
            if len(recs) == 0:  # empty page (bot-check / slow render) -> retry, never cache
                raise RuntimeError("Empty result (likely bot-check/slow render)")
            return recs, meta
        except Exception as e:
            last = e
            if attempt >= config.SCRAPE_RETRIES:
                break
            delay = backoffs[min(attempt, len(backoffs) - 1)] * (1 + random.uniform(0, 0.1))
            log.warning("Leg %s attempt %d failed (%s), backoff %.1fs", leg, attempt + 1, e, delay)
            await asyncio.sleep(delay)
    # Final fallback: return empty with not-exhausted (never cache, flagged downstream)
    if last and "Empty result" in str(last):
        return [], {"feeds": ["empty"], "feed_exhausted": False}
    raise last  # type: ignore[misc]


async def collect(req: FlightSearchRequest, source: BusinessDataSource) -> tuple[list[FlightRecord], dict]:
    """Fan-out per leg, enrich with capped tabs, merge/dedupe, filter, slice AFTER merge."""
    key = cache_key(req)
    if not req.force_fresh:
        cached = cache_get(key)
        if cached is not None:
            log.info("Cache hit (complete+fresh): %s", key)
            return _slice(sort_records(cached, req.sort_by), req.max_results), {"cached": True, "legs_exhausted": True, "total_available": len(cached)}
    else:
        log.info("force_fresh: skipping cache for %s", key)

    _, tab_conc = config._effective_concurrency()
    sem = asyncio.Semaphore(tab_conc)
    params = {
        "cabin_class": req.cabin_class.value, "currency": req.currency,
        "trip_type": req.trip_type.value, "adults": req.adults,
        "children": req.children, "infants": req.infants, "stops": req.stops,
    }
    legs = req.effective_legs()

    async def one_leg(leg):
        recs, meta = await _scrape_leg_with_retry(source, leg, params)
        # Enrich each in own tab (Lesson 3), tab fail = fallback flags, 0 retry.
        async def _enrich(r: FlightRecord):
            async with sem:
                try:
                    return await source.enrich(r)
                except Exception as e:
                    log.warning("Enrich tab failed (0 retry, flagged): %s", e)
                    r.detail_failed = True
                    r.detail_status = "Skipped"
                    return r

        enriched = await asyncio.gather(*[_enrich(r) for r in recs])
        return enriched, meta

    leg_results = await asyncio.gather(*[one_leg(l) for l in legs])

    merged: list[FlightRecord] = []
    index_of: dict[tuple, int] = {}
    raw_total = 0
    legs_exhausted = True
    for recs, meta in leg_results:
        raw_total += len(recs)
        if not meta.get("feed_exhausted", False):
            legs_exhausted = False
        for r in recs:  # Lesson 2: full-key dedupe, prefer priced row on collision
            k = r.dedupe_key()
            if k in index_of:
                # Same flight seen twice (e.g. one aria node priced, another
                # "Total price is unavailable"): keep the priced one so a real
                # price is never overwritten by a price-less duplicate.
                i = index_of[k]
                if merged[i].price is None and r.price is not None:
                    merged[i] = r
                continue
            index_of[k] = len(merged)
            merged.append(r)

    merged = clean_all(merged)
    priced = [r.price for r in merged if r.price is not None]
    price_stats = {
        "count": len(merged),
        "priced": len(priced),
        "min_price": min(priced) if priced else None,
        "max_price": max(priced) if priced else None,
        "currency": req.currency,
    }
    filtered = apply_filters(merged, req)
    filter_warning = None
    if merged and not filtered:
        # Never let a too-tight filter silently turn a successful scrape into an
        # empty run. Surface the real price range and return the unfiltered rows.
        if price_stats["priced"] == 0:
            filter_warning = (
                f"All {len(merged)} scraped flights were removed by filters, but none "
                f"had a parsed price (price parsing may be failing). Returning unfiltered results."
            )
        else:
            filter_warning = (
                f"All {len(merged)} scraped flights were removed by your filters. "
                f"Parsed price range: {price_stats['min_price']}..{price_stats['max_price']} "
                f"{req.currency} ({price_stats['priced']} priced). Returning unfiltered results."
            )
        log.warning(filter_warning)
        filtered = merged
    cache_set(key, filtered, legs_exhausted)
    # total_available = unique post-dedupe/filter count (raw aria nodes duplicate ~5x).
    return _slice(sort_records(filtered, req.sort_by), req.max_results), {
        "cached": False, "legs_exhausted": legs_exhausted,
        "total_available": len(filtered), "raw_total": raw_total,
        "price_stats": price_stats, "filter_warning": filter_warning,
    }


def _slice(records: list[FlightRecord], max_results: int) -> list[FlightRecord]:
    # Lesson 1: slice AFTER merge/dedupe, never per-feed.
    return records[:max_results]


def partial_note(records: list[FlightRecord], total_available: int) -> str:
    skipped = sum(1 for r in records if r.detail_failed or r.price_missing)
    if skipped:
        return (f"{len(records) - skipped}/{len(records)} complete, {skipped} price-unavailable "
                f"(Google shows 'Total price is unavailable') of {total_available} available")
    return f"{len(records)}/{total_available} complete"
