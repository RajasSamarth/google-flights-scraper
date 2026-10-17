"""Live parser tests (no browser needed)."""
from app.adapters.flights_source import parse_aria_label
from app.models import Leg


def test_parse_aria_nonstop():
    lbl = ("From 7035 Indian rupees. Nonstop flight with Air India. Leaves Chhatrapati Shivaji Maharaj "
           "International Airport Mumbai at 11:15 AM on Tuesday, December 1 and arrives at Indira Gandhi "
           "International Airport at 1:35 PM on Tuesday, December 1. Total duration 2 hr 20 min. Select flight")
    r = parse_aria_label(lbl, Leg(origin="BOM", destination="DEL", date="2026-12-01"),
                         {"currency": "INR", "cabin_class": "economy", "trip_type": "one-way"})
    assert r is not None
    assert r.airline == "Air India"
    assert r.price == 7035.0 and r.currency == "INR"
    assert r.dep_time == "11:15 AM" and r.arr_time == "1:35 PM"
    assert r.duration_min == 140 and r.stops == 0


def test_parse_aria_one_stop_usd():
    lbl = ("From 450 US dollars. 1 stop flight with Emirates. Leaves JFK at 7:00 PM and arrives at DXB "
           "at 3:30 PM. Total duration 14 hr 30 min. Select flight")
    r = parse_aria_label(lbl, Leg(origin="JFK", destination="DXB", date="2026-12-01"),
                         {"currency": "USD", "cabin_class": "economy", "trip_type": "one-way"})
    assert r is not None
    assert r.stops == 1 and r.duration_min == 870


def test_parse_aria_rejects_bare():
    assert parse_aria_label("6E-2345 BOM DEL", Leg(origin="BOM", destination="DEL", date="2026-12-01"), {}) is None
    assert parse_aria_label("Select flight", Leg(origin="BOM", destination="DEL", date="2026-12-01"), {}) is None


def test_parse_aria_no_price_kept_flagged():
    # Price-less card must be KEPT (price_missing=True), never silently dropped.
    lbl = ("Nonstop flight with Air India. Leaves Chhatrapati Shivaji Maharaj "
           "International Airport Mumbai at 11:15 AM on Tuesday, December 1 and arrives at Indira Gandhi "
           "International Airport at 1:35 PM on Tuesday, December 1. Total duration 2 hr 20 min. Select flight")
    r = parse_aria_label(lbl, Leg(origin="BOM", destination="DEL", date="2026-12-01"),
                         {"currency": "INR", "cabin_class": "economy", "trip_type": "one-way"})
    assert r is not None
    assert r.airline == "Air India"
    assert r.price is None and r.price_missing is True
    assert r.dep_time == "11:15 AM" and r.detail_failed is True
