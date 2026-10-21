"""Tests for Actor helper functions (KVS keys, webhook formats, relative dates)."""
import re
from datetime import date

from src.actor_utils import (
    apply_relative_dates,
    effective_format,
    record_key,
    rows_to_export,
)

# Apify KVS record keys may only use these characters.
ALLOWED = re.compile(r"^[A-Za-z0-9!\-_.'()]+$")


def test_record_key_is_valid_for_apify():
    key = record_key("BOM-DEL@2026-12-01|economy|2A0C0I|INR")
    assert len(key) <= 256
    assert ALLOWED.match(key), key


def test_record_key_is_deterministic_and_distinct():
    a = record_key("BOM-DEL@2026-12-01|economy|1A0C0I|INR")
    b = record_key("BOM-DEL@2026-12-01|economy|2A0C0I|INR")
    assert a == record_key("BOM-DEL@2026-12-01|economy|1A0C0I|INR")
    assert a != b


def test_record_key_handles_long_input():
    key = record_key("x" * 400)
    assert len(key) <= 256
    assert ALLOWED.match(key)


def test_effective_format_autodetects_discord_and_slack():
    assert effective_format("https://discord.com/api/webhooks/1/abc") == "discord"
    assert effective_format("https://hooks.slack.com/services/x") == "slack"
    assert effective_format("https://example.com/hook") == "json"


def test_effective_format_explicit_wins():
    assert effective_format("https://discord.com/api/webhooks/1/abc", "json") == "discord"
    assert effective_format("https://example.com/hook", "slack") == "slack"


def test_relative_departure_date():
    payload = {"departure": "BOM", "destination": "DEL", "trip_type": "one-way"}
    out = apply_relative_dates(
        payload, {"depart_days_ahead": 30}, today=date(2026, 10, 21)
    )
    assert out["outbound_date"] == "2026-11-20"


def test_relative_trip_length_sets_round_trip():
    payload = {"departure": "BOM", "destination": "DEL"}
    out = apply_relative_dates(
        payload,
        {"depart_days_ahead": 10, "trip_length_days": 7},
        today=date(2026, 10, 21),
    )
    assert out["outbound_date"] == "2026-10-31"
    assert out["return_date"] == "2026-11-07"
    assert out["trip_type"] == "round-trip"


def test_relative_trip_length_with_fixed_date():
    payload = {"departure": "BOM", "destination": "DEL", "outbound_date": "2026-12-01"}
    out = apply_relative_dates(
        payload, {"trip_length_days": 7}, today=date(2026, 10, 21)
    )
    assert out["return_date"] == "2026-12-08"
    assert out["trip_type"] == "round-trip"


def test_relative_dates_ignored_for_multi_city():
    payload = {
        "trip_type": "multi-city",
        "legs": [{"origin": "BOM", "destination": "DEL", "date": "2026-12-01"}],
    }
    out = apply_relative_dates(
        payload,
        {"depart_days_ahead": 10, "trip_length_days": 7},
        today=date(2026, 10, 21),
    )
    assert "outbound_date" not in out
    assert out["trip_type"] == "multi-city"


def test_relative_dates_noop_without_fields():
    payload = {"departure": "BOM", "outbound_date": "2026-12-01"}
    assert apply_relative_dates(payload, {}, today=date(2026, 10, 21)) == payload


def test_rows_to_export_keeps_everything_when_unmetered():
    flights = [{"id": i} for i in range(3)]
    assert rows_to_export(flights, 0, False) == flights


def test_rows_to_export_clips_to_charged_rows():
    flights = [{"id": i} for i in range(3)]
    assert rows_to_export(flights, 2, True) == flights[:2]


def test_rows_to_export_handles_zero_and_overcount():
    flights = [{"id": i} for i in range(3)]
    assert rows_to_export(flights, 0, True) == []
    assert rows_to_export(flights, -1, True) == []
    assert rows_to_export(flights, 99, True) == flights
