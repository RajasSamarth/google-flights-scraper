"""Tests for post-scrape result filters."""
from app.models import FlightRecord, FlightSearchRequest
from app.services.collector import apply_filters, parse_clock, sort_records


def _rec(**kwargs) -> FlightRecord:
    base = {
        "airline": "IndiGo",
        "dep_airport": "BOM",
        "arr_airport": "DEL",
        "flight_date": "2026-12-01",
        "dep_time": "08:00 AM",
        "price": 5000.0,
        "duration_min": 120,
    }
    base.update(kwargs)
    return FlightRecord(**base)


def _req(**kwargs) -> FlightSearchRequest:
    base = {"departure": "BOM", "destination": "DEL", "outbound_date": "2026-12-01"}
    base.update(kwargs)
    return FlightSearchRequest(**base)


def test_parse_clock_variants():
    assert parse_clock("08:00 AM") == 480
    assert parse_clock("14:30") == 870
    assert parse_clock("12:00 AM") == 0
    assert parse_clock("12:00 PM") == 720
    assert parse_clock("bad") is None


def test_filter_by_airline_price_and_duration():
    req = _req(airlines=["indigo"], max_price=6000, max_duration_minutes=180)
    records = [
        _rec(),
        _rec(airline="Air India", price=4000.0, duration_min=200),
        _rec(price=9000.0),
    ]
    out = apply_filters(records, req)
    assert len(out) == 1
    assert out[0].airline == "IndiGo"


def test_filter_departure_window():
    req = _req(departure_time_from="06:00", departure_time_to="10:00")
    records = [_rec(dep_time="08:00 AM"), _rec(dep_time="11:00 AM")]
    out = apply_filters(records, req)
    assert len(out) == 1
    assert out[0].dep_time == "08:00 AM"


def test_no_filters_keeps_everything():
    records = [_rec(), _rec(airline="Air India", price=100.0)]
    assert len(apply_filters(records, _req())) == 2


def test_filter_max_price_per_person():
    req = _req(adults=2, max_price_per_person=5000)
    records = [_rec(price=9000.0), _rec(price=12000.0)]
    out = apply_filters(records, req)
    assert len(out) == 1
    assert out[0].price == 9000.0


def test_per_person_filter_counts_children():
    # 9000 total / 2 passengers = 4500 per person -> kept
    req = _req(adults=1, children=1, max_price_per_person=5000)
    assert len(apply_filters([_rec(price=9000.0)], req)) == 1


def test_sort_by_price_puts_unpriced_last():
    records = [_rec(price=None), _rec(price=9000.0), _rec(price=4000.0)]
    out = sort_records(records, "price")
    assert [r.price for r in out] == [4000.0, 9000.0, None]


def test_sort_by_departure_time():
    records = [_rec(dep_time="11:00 AM"), _rec(dep_time="06:30 AM"), _rec(dep_time=None)]
    out = sort_records(records, "departure")
    assert [r.dep_time for r in out] == ["06:30 AM", "11:00 AM", None]


def test_sort_google_keeps_order():
    records = [_rec(price=9000.0), _rec(price=4000.0)]
    assert sort_records(records, "google") == records

