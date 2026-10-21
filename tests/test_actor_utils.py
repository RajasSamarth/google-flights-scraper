"""Tests for Actor helper functions (KVS keys, webhook formats)."""
import re

from src.actor_utils import effective_format, record_key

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
