"""Collector tests: fan-out, dedupe-key, slice-after-merge, cache-exhausted flag."""
import os

os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"

import asyncio

from app.adapters.flights_source import SyntheticDataSource
from app.models import FlightSearchRequest
from app.services import collector as col


def _req(**kw):
    base = {"departure": "BOM", "destination": "DEL", "outbound_date": "2026-12-01",
            "trip_type": "one-way", "cabin_class": "economy", "currency": "INR", "max_results": 50}
    base.update(kw)
    return FlightSearchRequest(**base)


def test_merge_dedupe_slice_after():
    col._cache.clear()
    src = SyntheticDataSource(total_available=87)
    req = _req(max_results=20)
    recs, meta = asyncio.run(col.collect(req, src))
    assert meta["total_available"] == 87
    assert len(recs) == 20  # sliced AFTER merge
    keys = [r.dedupe_key() for r in recs]
    assert len(set(keys)) == len(keys)  # full-key dedupe, no collapse
    # Dedupe key includes flight_no+times, not just airline+route:
    assert all(k[1] or k[2] for k in keys)


def test_partial_note_flags():
    src = SyntheticDataSource(total_available=30)
    req = _req(max_results=30)
    col._cache.clear()
    recs, meta = asyncio.run(col.collect(req, src))
    note = col.partial_note(recs, meta["total_available"])
    assert "price-unavailable" in note  # patterned missing fields flagged, never silent


def test_dedupe_prefers_priced_duplicate():
    """Same flight twice (price-less node first, priced node second): keep priced."""
    from app.models import FlightRecord

    class DupSource:
        async def search_leg(self, leg, params):
            base = dict(dep_airport="BOM", arr_airport="DEL", flight_date="2026-12-01",
                        cabin_class="economy", trip_type="one-way", currency="INR",
                        booking_link="http://x", detail_status="Skipped",
                        detail_failed=True)
            return ([
                FlightRecord(airline="Air India", dep_time="11:15 AM", arr_time="1:35 PM",
                             duration="2h 20m", stops=0, price=None, price_missing=True, **base),
                FlightRecord(airline="Air India", dep_time="11:15 AM", arr_time="1:35 PM",
                             duration="2h 20m", stops=0, price=7035.0, price_missing=False, **base),
            ], {"feeds": ["t"], "feed_exhausted": True})

        async def enrich(self, r):
            if r.price is not None:
                r.detail_failed = False
                r.detail_status = "Complete"
            return r

    col._cache.clear()
    recs, meta = asyncio.run(col.collect(_req(max_results=10), DupSource()))
    assert meta["total_available"] == 1
    assert recs[0].price == 7035.0 and recs[0].detail_status == "Complete"


def test_cache_reuse_only_if_complete():
    col._cache.clear()
    src = SyntheticDataSource(total_available=10)
    req = _req(max_results=10)
    recs1, _ = asyncio.run(col.collect(req, src))
    # Poison cache with incomplete flag -> must NOT reuse
    col._cache[col.cache_key(req)] = (__import__("time").time(), recs1, False)
    assert col.cache_get(col.cache_key(req)) is None
    # Complete flag -> reuse
    col._cache[col.cache_key(req)] = (__import__("time").time(), recs1, True)
    assert col.cache_get(col.cache_key(req)) is not None


def test_fail_on_page_gap_flagged():
    col._cache.clear()
    src = SyntheticDataSource(total_available=40, fail_on_page=1)
    req = _req(max_results=40)
    recs, meta = asyncio.run(col.collect(req, src))
    assert len(recs) < 40  # gap visible, not silently filled


def test_force_fresh_bypasses_cache():
    col._cache.clear()
    src = SyntheticDataSource(total_available=10)
    req = _req(max_results=10)
    recs1, meta1 = asyncio.run(col.collect(req, src))
    assert meta1["cached"] is False
    recs2, meta2 = asyncio.run(col.collect(req, src))
    assert meta2["cached"] is True  # within TTL -> cached
    req_fresh = _req(max_results=10, force_fresh=True)
    recs3, meta3 = asyncio.run(col.collect(req_fresh, src))
    assert meta3["cached"] is False  # force_fresh always re-scrapes
    assert len(recs3) == len(recs1)


def test_stale_cache_not_reused():
    import time as _t
    col._cache.clear()
    src = SyntheticDataSource(total_available=5)
    req = _req(max_results=5)
    recs1, _ = asyncio.run(col.collect(req, src))
    # Backdate entry beyond TTL -> must NOT reuse (stale prices rejected)
    from app import config as _cfg
    old_ttl = _cfg.CACHE_TTL_SECONDS
    try:
        _cfg.CACHE_TTL_SECONDS = 600
        col._cache[col.cache_key(req)] = (_t.time() - 601, recs1, True)
        assert col.cache_get(col.cache_key(req)) is None
    finally:
        _cfg.CACHE_TTL_SECONDS = old_ttl


def test_filters_never_silently_erase_all_results():
    """A too-tight filter must return unfiltered rows plus a price-range warning."""
    from app.models import FlightRecord

    class PricedSource:
        async def search_leg(self, leg, params):
            base = dict(dep_airport="BOM", arr_airport="DEL", flight_date="2026-12-01",
                        cabin_class="economy", trip_type="one-way", currency="INR",
                        booking_link="http://x", detail_status="Skipped",
                        detail_failed=True)
            return ([
                FlightRecord(airline="IndiGo", dep_time="08:00 AM", arr_time="10:00 AM",
                             duration="2h", stops=0, price=15000.0, **base),
                FlightRecord(airline="Air India", dep_time="09:00 AM", arr_time="11:00 AM",
                             duration="2h", stops=0, price=18000.0, **base),
            ], {"feeds": ["t"], "feed_exhausted": True})

        async def enrich(self, r):
            return r

    col._cache.clear()
    recs, meta = asyncio.run(col.collect(_req(max_price=10000), PricedSource()))
    assert len(recs) == 2  # fallback returns the unfiltered rows
    assert meta["filter_warning"]
    assert meta["price_stats"]["min_price"] == 15000.0
    assert meta["price_stats"]["max_price"] == 18000.0

