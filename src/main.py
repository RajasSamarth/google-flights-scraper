"""Apify Actor entry point for the Google Flights scraper.

This wraps the existing FastAPI/Playwright scraping engine (the `app` package)
so it can run as an Apify Actor:

* Input is read from the Apify platform (see `.actor/input_schema.json`).
* Each scraped flight is pushed to the default dataset.
* Search metadata is stored in the key-value store under the `SUMMARY` key.
* The rendered Excel workbook is stored in the key-value store under `OUTPUT`.
"""
from __future__ import annotations

import os
from pathlib import Path

from apify import Actor

# Import the existing scraping engine. These imports read env vars at import
# time, so we set sane defaults for the Apify runtime *before* importing them.
os.environ.setdefault("USE_PLAYWRIGHT_SOURCE", "1")
os.environ.setdefault("HEADLESS", "true")
os.environ.setdefault("OUTPUT_DIR", "./outputs")

from app.models import FlightSearchRequest  # noqa: E402
from app.services.jobs import search_flights_direct  # noqa: E402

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
)


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        Actor.log.info("Actor input: %s", actor_input)

        # Build the request payload (ignore Apify-only keys like usePlaywrightSource).
        payload = {
            key: actor_input[key]
            for key in INPUT_FLIGHT_FIELDS
            if actor_input.get(key) is not None
        }

        if not payload:
            raise ValueError(
                "No search parameters provided. Supply departure/destination/outbound_date "
                "or a `legs` array."
            )

        try:
            request = FlightSearchRequest(**payload)
        except Exception as exc:  # pydantic ValidationError
            raise ValueError(f"Invalid input: {exc}") from exc

        # Toggle the live vs synthetic source *before* the search runs, since the
        # engine reads this env var at call time.
        use_live = actor_input.get("usePlaywrightSource", True)
        os.environ["USE_PLAYWRIGHT_SOURCE"] = "1" if use_live else "0"

        Actor.log.info(
            "Starting search: %s -> %s (%s, %s)",
            request.departure or "multi-city",
            request.destination or "",
            request.trip_type.value,
            request.cabin_class.value,
        )

        result = await search_flights_direct(request)

        flights = result.get("flights", []) or []
        Actor.log.info("Scraped %d flight(s).", len(flights))

        if flights:
            await Actor.push_data(flights)

        # Metadata (everything except the (large) flight array).
        summary = {key: value for key, value in result.items() if key != "flights"}
        await Actor.set_value("SUMMARY", summary)

        # Store the Excel export in the key-value store for easy download.
        file_path = result.get("file_path")
        if file_path and Path(file_path).exists():
            excel_bytes = Path(file_path).read_bytes()
            await Actor.set_value(
                "OUTPUT",
                excel_bytes,
                content_type=(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
            )
            Actor.log.info("Excel export stored in key-value store as OUTPUT.")

        Actor.log.info("Done. %s", result.get("note", ""))
