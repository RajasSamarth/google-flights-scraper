"""Tests for the pay-per-event pricing payload."""
from scripts.setup_monetization import build_pricing_payload


def test_pricing_payload_uses_synthetic_events():
    payload = build_pricing_payload(0.001, 0.0025)
    info = payload["pricingInfos"][0]
    assert info["pricingModel"] == "PAY_PER_EVENT"

    events = info["pricingPerEvent"]["actorChargeEvents"]
    result = events["apify-default-dataset-item"]
    start = events["apify-actor-start"]

    assert result["eventPriceUsd"] == 0.001
    assert result["isPrimaryEvent"] is True
    assert start["eventPriceUsd"] == 0.0025
    assert start["isOneTimeEvent"] is True


def test_pricing_payload_rounds_prices():
    payload = build_pricing_payload(0.001234567, 0.002345678)
    events = payload["pricingInfos"][0]["pricingPerEvent"]["actorChargeEvents"]
    assert events["apify-default-dataset-item"]["eventPriceUsd"] == 0.001235
    assert events["apify-actor-start"]["eventPriceUsd"] == 0.002346
