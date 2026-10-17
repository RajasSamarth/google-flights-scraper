"""Cleaner tests: _clean empty->None, paired price trust, duration regex."""
from app.adapters.flights_source import parse_duration, parse_price_paired
from app.models import FlightRecord
from app.services.cleaner import clean_record


def test_clean_empty_to_none():
    r = clean_record(FlightRecord(airline="  ", flight_no="", dep_airport="BOM", price=None))
    assert r.airline is None
    assert r.flight_no is None
    assert r.price_missing is True
    assert r.detail_status == "Skipped"  # flags preserved, never silent


def test_price_only_trusted_when_paired():
    amt, cur, trusted = parse_price_paired("₹ 5,299 round trip", "INR")
    assert trusted and amt == 5299.0 and cur == "INR"
    amt2, _, trusted2 = parse_price_paired("6E-2345", "INR")  # bare flight_no must NOT parse
    assert not trusted2 and amt2 is None


def test_duration_regex():
    label, mins = parse_duration("2h 35m")
    assert mins == 155 and label == "2h 35m"
    label2, mins2 = parse_duration("6E-2345")  # bare number not a duration
    assert mins2 is None and label2 is None
