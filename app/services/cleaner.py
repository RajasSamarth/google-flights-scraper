"""Cleaner: _clean empty->None, strict types, duration/price normalization."""
from __future__ import annotations

from app.adapters.flights_source import parse_duration
from app.models import FlightRecord


def _clean(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return v if v else None
    return v


def clean_record(r: FlightRecord) -> FlightRecord:
    r.airline = _clean(r.airline)
    r.flight_no = _clean(r.flight_no)
    r.dep_airport = _clean(r.dep_airport)
    r.arr_airport = _clean(r.arr_airport)
    r.dep_time = _clean(r.dep_time)
    r.arr_time = _clean(r.arr_time)
    r.booking_link = _clean(r.booking_link)
    r.layovers = _clean(r.layovers)
    # Duration pattern: re-derive duration_min from duration label when missing.
    if r.duration and r.duration_min is None:
        _, mins = parse_duration(r.duration)
        r.duration_min = mins
    if isinstance(r.stops, str):
        s = r.stops.strip().lower()
        r.stops = 0 if "nonstop" in s or s == "0" else None
    if r.price is not None:
        try:
            r.price = float(r.price)
        except (ValueError, TypeError):
            r.price = None
    r.price_missing = r.price is None
    # Lesson 8: derive detail status from flags, never silent.
    r.detail_status = "Complete" if not r.detail_failed else "Skipped"
    return r


def clean_all(records: list[FlightRecord]) -> list[FlightRecord]:
    return [clean_record(r) for r in records]
