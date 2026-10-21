"""Configure pay-per-event pricing for the Google Flights Actor.

The script reads the Actor's current pricing, prints it, and (with ``--apply``)
replaces it with the pricing below. It never needs the Apify Console.

    PowerShell:
        $env:APIFY_TOKEN = "apify_api_..."
        python scripts/setup_monetization.py --dry-run
        python scripts/setup_monetization.py --apply

Default prices ($1 per 1,000 results):

* ``apify-actor-start``: $0.0025 per event. Apify charges one event per GB of
  memory (minimum one), so a 2 GB run costs $0.005.
* ``apify-default-dataset-item``: $0.001 per flight row, the primary event.

Both events are synthetic: Apify charges them automatically when rows are
pushed to the default dataset, so the Actor needs no manual ``Actor.charge``
call. The per-result price also covers the Excel workbook and price alerts.
"""
from __future__ import annotations

import argparse
import json
import os

import httpx

API_BASE = "https://api.apify.com/v2/acts"
DEFAULT_ACTOR_ID = "5R4NSePZNT57MAgRN"


def build_pricing_payload(result_price: float, start_price: float) -> dict:
    """Build the ``pricingInfos`` body accepted by ``PUT /v2/acts/{id}``."""
    return {
        "pricingInfos": [
            {
                "pricingModel": "PAY_PER_EVENT",
                "pricingPerEvent": {
                    "actorChargeEvents": {
                        "apify-actor-start": {
                            "eventTitle": "Actor start",
                            "eventDescription": (
                                "Charged when the Actor starts. One event per GB "
                                "of memory (minimum one), so a 2 GB run costs "
                                "two events."
                            ),
                            "eventPriceUsd": round(float(start_price), 6),
                            "isOneTimeEvent": True,
                        },
                        "apify-default-dataset-item": {
                            "eventTitle": "Flight result",
                            "eventDescription": (
                                "One flight row saved to the default dataset."
                            ),
                            "eventPriceUsd": round(float(result_price), 6),
                            "isPrimaryEvent": True,
                        },
                    }
                },
            }
        ]
    }


def current_events(actor: dict) -> dict:
    """Return the chargeable events from the Actor's latest pricing record."""
    infos = actor.get("pricingInfos") or []
    if not infos:
        return {}
    return (
        (infos[-1].get("pricingPerEvent") or {}).get("actorChargeEvents") or {}
    )


def _print_events(title: str, events: dict) -> None:
    print(title)
    if not events:
        print("  (none)")
        return
    print(json.dumps(events, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Set Apify pay-per-event pricing for the flights Actor."
    )
    parser.add_argument(
        "--actor-id",
        default=DEFAULT_ACTOR_ID,
        help=f"Actor ID or user~actor slug (default: {DEFAULT_ACTOR_ID}).",
    )
    parser.add_argument(
        "--result-price",
        type=float,
        default=0.001,
        help="USD per flight row (default: 0.001 = $1 per 1,000 rows).",
    )
    parser.add_argument(
        "--start-price",
        type=float,
        default=0.0025,
        help="USD per actor-start event (default: 0.0025; ~$0.005 per 2 GB run).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the pricing. Without this flag the script only prints it.",
    )
    args = parser.parse_args()

    if args.result_price <= 0:
        raise SystemExit("--result-price must be greater than zero.")
    if args.start_price < 0:
        raise SystemExit("--start-price cannot be negative.")

    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise SystemExit(
            "APIFY_TOKEN is not set. Export it or use the GitHub monetize workflow."
        )

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    url = f"{API_BASE}/{args.actor_id}"
    payload = build_pricing_payload(args.result_price, args.start_price)

    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers=headers)
        if resp.status_code != 200:
            raise SystemExit(f"Could not read Actor ({resp.status_code}): {resp.text}")

        _print_events("Current pricing:", current_events(resp.json().get("data", {})))
        _print_events(
            "\nRequested pricing:",
            payload["pricingInfos"][0]["pricingPerEvent"]["actorChargeEvents"],
        )

        if not args.apply:
            print("\nDry run. Re-run with --apply to set this pricing.")
            return

        resp = client.put(url, headers=headers, json=payload)
        if resp.status_code not in (200, 201):
            if "cannot-monetize-without-payout-billing-info" in resp.text:
                raise SystemExit(
                    "Apify requires payout billing info before monetization.\n"
                    f"Open https://console.apify.com/actors/{args.actor_id}/publication\n"
                    "and complete the Payout billing details, then re-run this "
                    "workflow."
                )
            raise SystemExit(
                f"Failed to set pricing ({resp.status_code}): {resp.text}"
            )

        _print_events(
            "\nPricing applied:",
            current_events(resp.json().get("data", {})),
        )
        print(f"\nConsole: https://console.apify.com/actors/{args.actor_id}/publication")


if __name__ == "__main__":
    main()
