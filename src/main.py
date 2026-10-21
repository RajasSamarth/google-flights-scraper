"""Apify Actor entry point for the Google Flights scraper.

Wraps the existing FastAPI/Playwright scraping engine (the `app` package) so it
can run as an Apify Actor:

* Reads input from the Apify platform (see `.actor/input_schema.json`).
* Optionally routes browser traffic through Apify Proxy.
* Pushes each scraped flight to the default dataset.
* Stores search metadata in the key-value store under `SUMMARY`.
* Stores the rendered Excel workbook in the key-value store under `OUTPUT`.
* Tracks per-route minimum prices across runs (`price-history` store) and can
  fire a webhook alert on a price drop or on failure.
"""
from __future__ import annotations

import inspect
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from apify import Actor

# The engine reads these env vars at import time, so set defaults before import.
os.environ.setdefault("USE_PLAYWRIGHT_SOURCE", "1")
os.environ.setdefault("HEADLESS", "true")
os.environ.setdefault("OUTPUT_DIR", "./outputs")

from app.models import FlightSearchRequest  # noqa: E402
from app.services.jobs import search_flights_direct  # noqa: E402
from .actor_utils import (  # noqa: E402
    apply_relative_dates,
    effective_format,
    record_key,
    rows_to_export,
)

# Surface the engine's INFO/WARNING logs in the Apify run log.
_app_log = logging.getLogger("app")
_app_log.setLevel(logging.INFO)
if not _app_log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    _app_log.addHandler(_handler)
    _app_log.propagate = False

ACTOR_NAME = "google-flights-scraper"
PRICE_STORE_NAME = "price-history"

INPUT_FLIGHT_FIELDS = (
    "departure",
    "destination",
    "outbound_date",
    "return_date",
    "legs",
    "trip_type",
    "adults",
    "children",
    "infants",
    "cabin_class",
    "currency",
    "stops",
    "max_results",
    "force_fresh",
    # filters
    "airlines",
    "max_price",
    "max_price_per_person",
    "max_duration_minutes",
    "departure_time_from",
    "departure_time_to",
    "sort_by",
)


def _route_key(req: FlightSearchRequest) -> str:
    legs = "+".join(f"{l.origin}-{l.destination}@{l.date}" for l in req.effective_legs())
    pax = f"{req.adults}A{req.children}C{req.infants}I"
    return f"{legs}|{req.cabin_class.value}|{pax}|{req.currency}"


def _alert_message(payload: dict) -> str:
    """Human-readable one-liner for Slack/Discord webhooks."""
    event = payload.get("event")
    if event == "price_drop":
        return (
            f"Price drop on {payload.get('route')}: "
            f"{payload.get('current_min_price')} {payload.get('currency')} "
            f"({payload.get('price_change_percent')}% vs previous "
            f"{payload.get('previous_min_price')})"
        )
    if event == "actor_failed":
        return f"Google Flights Actor failed: {payload.get('error')}"
    return str(payload)


async def _post_webhook(url: str, payload: dict, fmt: str = "json") -> None:
    """Best-effort webhook delivery; never breaks the run."""
    fmt = effective_format(url, fmt)
    body: dict = payload
    if fmt == "slack":
        body = {"text": _alert_message(payload)}
    elif fmt == "discord":
        body = {"content": _alert_message(payload)}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
        Actor.log.info("Webhook delivered to %s", url)
    except Exception as exc:  # noqa: BLE001 - alerting must not fail the run
        Actor.log.warning("Webhook delivery failed: %s", exc)


async def _resolve_proxy_url(actor_input: dict) -> str | None:
    """Create an Apify Proxy configuration and return a proxy URL (or None)."""
    proxy_input = actor_input.get("proxyConfiguration")
    if proxy_input is None:
        proxy_input = {"useApifyProxy": True}
    if (
        isinstance(proxy_input, dict)
        and proxy_input.get("useApifyProxy") is False
        and not proxy_input.get("proxyUrls")
    ):
        return None
    try:
        config = await Actor.create_proxy_configuration(actor_proxy_input=proxy_input)
    except Exception as exc:  # noqa: BLE001
        Actor.log.warning("Proxy configuration failed, continuing without proxy: %s", exc)
        return None
    if config is None:
        return None
    try:
        new_url = getattr(config, "new_url", None)
        if callable(new_url):
            url = new_url()
            if inspect.isawaitable(url):
                url = await url
            return url
        info = await config.new_proxy_info()
        return getattr(info, "url", None) if info else None
    except Exception as exc:  # noqa: BLE001
        Actor.log.warning("Could not obtain a proxy URL: %s", exc)
        return None


def _price_stats(flights: list[dict], history: dict) -> dict:
    prices = [f.get("price") for f in flights if f.get("price") is not None]
    current_min = min(prices) if prices else None
    previous_min = history.get("last_min_price")
    change_pct = None
    if previous_min not in (None, 0) and current_min is not None:
        change_pct = round((current_min - previous_min) / previous_min * 100, 2)
    best = history.get("best_min_price")
    if current_min is not None and (best is None or current_min < best):
        best = current_min
    return {
        "current_min_price": current_min,
        "previous_min_price": previous_min,
        "price_change_percent": change_pct,
        "best_min_price": best,
    }


async def _run(actor_input: dict) -> None:
    payload = {
        key: actor_input[key]
        for key in INPUT_FLIGHT_FIELDS
        if actor_input.get(key) is not None
    }
    payload = apply_relative_dates(payload, actor_input)
    if not payload:
        raise ValueError(
            "No search parameters provided. Supply departure/destination/outbound_date "
            "or a `legs` array."
        )

    try:
        request = FlightSearchRequest(**payload)
    except Exception as exc:  # pydantic ValidationError
        raise ValueError(f"Invalid input: {exc}") from exc

    # Toggle live vs synthetic source before the search runs.
    use_live = actor_input.get("usePlaywrightSource", True)
    os.environ["USE_PLAYWRIGHT_SOURCE"] = "1" if use_live else "0"

    # Proxy
    proxy_url = await _resolve_proxy_url(actor_input)
    if proxy_url:
        os.environ["APIFY_PROXY_URL"] = proxy_url
        Actor.log.info(
            "Browser traffic will use proxy %s.",
            urlparse(proxy_url).hostname or "unknown",
        )
    else:
        os.environ.pop("APIFY_PROXY_URL", None)
        Actor.log.info("Running without proxy.")

    # Price history (named store persists across runs). Analytics must never
    # break a scrape, so any storage error is downgraded to a warning.
    route_key = _route_key(request)
    history_key = record_key(route_key)
    history: dict = {}
    store = None
    if bool(actor_input.get("trackPriceHistory", True)):
        try:
            store = await Actor.open_key_value_store(name=PRICE_STORE_NAME)
            history = await store.get_value(history_key) or {}
        except Exception as exc:  # noqa: BLE001
            Actor.log.warning("Price history unavailable: %s", exc)
            store, history = None, {}

    Actor.log.info(
        "Starting search: %s -> %s (%s, %s)",
        request.departure or "multi-city",
        request.destination or "",
        request.trip_type.value,
        request.cabin_class.value,
    )
    await Actor.set_status_message("Scraping Google Flights...")

    result = await search_flights_direct(request)
    flights = result.get("flights", []) or []
    raw_total = int(result.get("raw_total", len(flights)) or 0)
    Actor.log.info(
        "Scraped %d flight(s) (%d raw row(s) before filters).", len(flights), raw_total
    )
    stats = result.get("price_stats") or {}
    if stats:
        Actor.log.info(
            "Parsed prices: %s..%s %s (%s of %s rows priced).",
            stats.get("min_price"), stats.get("max_price"),
            stats.get("currency"), stats.get("priced"), stats.get("count"),
        )
    if result.get("filter_warning"):
        Actor.log.warning(result["filter_warning"])

    billed_flights = flights
    charged_count = 0
    pay_per_event = False
    excel_allowed = True
    if flights:
        charge_result = await Actor.push_data(flights)
        pay_per_event = bool(
            Actor.get_charging_manager().get_pricing_info().is_pay_per_event
        )
        charged_count = int(getattr(charge_result, "charged_count", 0) or 0)
        limit_reached = bool(
            getattr(charge_result, "event_charge_limit_reached", False)
        )
        if pay_per_event and limit_reached:
            # The user's spending limit clipped the dataset. Never expose the
            # uncharged tail through the Excel workbook.
            billed_flights = rows_to_export(flights, charged_count, True)
            excel_allowed = False
            Actor.log.warning(
                "Spending limit reached: saved %d of %d flight(s). "
                "The Excel export is skipped so uncharged rows are not exposed.",
                charged_count,
                len(flights),
            )

    # Summary (everything except the large flight array) + price analytics.
    summary = {key: value for key, value in result.items() if key != "flights"}
    price_stats = _price_stats(billed_flights, history)
    summary.update(price_stats)
    summary["route_key"] = route_key
    summary["record_key"] = history_key
    summary["billing"] = {
        "pay_per_event": pay_per_event,
        "rows_returned": len(flights),
        "rows_saved": len(billed_flights),
        "rows_charged": charged_count if pay_per_event else 0,
    }
    summary["filters"] = {
        "airlines": request.airlines,
        "max_price": request.max_price,
        "max_price_per_person": request.max_price_per_person,
        "max_duration_minutes": request.max_duration_minutes,
        "departure_time_from": request.departure_time_from,
        "departure_time_to": request.departure_time_to,
        "sort_by": request.sort_by,
    }
    await Actor.set_value("SUMMARY", summary)

    # Excel export -> key-value store.
    file_path = result.get("file_path")
    if file_path and Path(file_path).exists() and not excel_allowed:
        Actor.log.warning(
            "Excel export skipped because the run hit the user's spending limit."
        )
    elif file_path and Path(file_path).exists():
        try:
            await Actor.set_value(
                "OUTPUT",
                Path(file_path).read_bytes(),
                content_type=(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
            )
            Actor.log.info("Excel export stored in key-value store as OUTPUT.")
        except Exception as exc:  # noqa: BLE001
            Actor.log.warning("Could not store the Excel export: %s", exc)

    now = datetime.now(timezone.utc).isoformat()
    webhook = (actor_input.get("alertWebhookUrl") or "").strip() or None
    alert_fmt = (actor_input.get("alertWebhookFormat") or "json").strip().lower()

    # A live run that parsed zero rows means Google was not scraped successfully
    # (consent/captcha/proxy block). Fail loudly instead of reporting success.
    if not flights and use_live and raw_total == 0:
        raise RuntimeError(
            "Google Flights returned no results. The page was likely a consent "
            "screen or bot check, the proxy IP was blocked, or results had not "
            "rendered. Try again, switch the proxy group, or retry without proxy."
        )
    if not flights:
        Actor.log.warning("No flights matched the requested filters.")

    # Persist price history + fire a price-drop alert.
    if store is not None:
        entries = history.get("history") or []
        entries.append({"ts": now, "min_price": price_stats["current_min_price"]})
        history["history"] = entries[-60:]
        history["last_min_price"] = price_stats["current_min_price"]
        history["best_min_price"] = price_stats["best_min_price"]
        history["last_updated"] = now
        history["route_key"] = route_key
        try:
            await store.set_value(history_key, history)
        except Exception as exc:  # noqa: BLE001
            Actor.log.warning("Could not persist price history: %s", exc)

        threshold = float(actor_input.get("priceDropAlertPercent", 10) or 10)
        change = price_stats["price_change_percent"]
        if webhook and change is not None and change <= -abs(threshold):
            await _post_webhook(webhook, {
                "event": "price_drop",
                "actor": ACTOR_NAME,
                "route": route_key,
                "previous_min_price": price_stats["previous_min_price"],
                "current_min_price": price_stats["current_min_price"],
                "price_change_percent": change,
                "threshold_percent": threshold,
                "best_min_price": price_stats["best_min_price"],
                "currency": request.currency,
                "legs": [leg.model_dump() for leg in request.effective_legs()],
                "timestamp": now,
            }, alert_fmt)

    Actor.log.info("Done. %s", result.get("note", ""))


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        # Never log the webhook URL: it is a bearer credential.
        safe_input = {k: v for k, v in actor_input.items() if k != "alertWebhookUrl"}
        Actor.log.info("Actor input: %s", safe_input)

        webhook = (actor_input.get("alertWebhookUrl") or "").strip() or None
        alert_on_failure = bool(actor_input.get("alertOnFailure", True))
        alert_fmt = (actor_input.get("alertWebhookFormat") or "json").strip().lower()

        try:
            await _run(actor_input)
        except Exception as exc:
            Actor.log.exception("Actor run failed")
            if webhook and alert_on_failure:
                await _post_webhook(webhook, {
                    "event": "actor_failed",
                    "actor": ACTOR_NAME,
                    "run_id": os.getenv("ACTOR_RUN_ID"),
                    "error": str(exc),
                    "departure": actor_input.get("departure"),
                    "destination": actor_input.get("destination"),
                    "outbound_date": actor_input.get("outbound_date"),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }, alert_fmt)
            raise
