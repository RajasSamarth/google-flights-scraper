"""Create an Apify schedule that runs the Google Flights Actor on a cron.

The schedule is created on the Apify platform, so it keeps running even when this
machine is off. Run it once with your Apify API token:

    PowerShell:
        $env:APIFY_TOKEN = "apify_api_..."
        python scripts/setup_schedule.py `
            --actor-id 5R4NSePZNT57MAgRN `
            --cron "0 8 * * *" `
            --timezone "Asia/Kolkata" `
            --input '{\"departure\":\"BOM\",\"destination\":\"DEL\",\"outbound_date\":\"2026-12-01\",\"max_results\":50}'

    Bash:
        APIFY_TOKEN=apify_api_... python scripts/setup_schedule.py \
            --actor-id 5R4NSePZNT57MAgRN \
            --cron "0 8 * * *" \
            --timezone "Asia/Kolkata" \
            --input '{"departure":"BOM","destination":"DEL","outbound_date":"2026-12-01"}'

The `--actor-id` accepts either the numeric Actor ID (e.g. 5R4NSePZNT57MAgRN)
or the `username~actor-name` slug.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import httpx

API_URL = "https://api.apify.com/v2/schedules"


def build_payload(args: argparse.Namespace) -> dict:
    try:
        run_input = json.loads(args.input) if args.input else {}
    except json.JSONDecodeError as exc:
        raise SystemExit(f"--input is not valid JSON: {exc}")

    return {
        "name": args.name,
        "cronExpression": args.cron,
        "timezone": args.timezone,
        "isEnabled": True,
        "description": "Scheduled runs of the Google Flights scraper",
        "actions": [
            {
                "type": "RUN_ACTOR",
                "actorId": args.actor_id,
                "runInput": {
                    "body": json.dumps(run_input),
                    "contentType": "application/json; charset=utf-8",
                },
                "runOptions": {
                    "build": "latest",
                    "timeoutSecs": args.timeout,
                    "memoryMbytes": args.memory,
                    "maxTotalChargeUsd": args.max_charge,
                    "restartOnError": False,
                },
            }
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an Apify schedule for the flights Actor.")
    parser.add_argument("--actor-id", required=True, help="Actor ID (5R4NSePZNT57MAgRN) or slug (user~actor-name).")
    parser.add_argument("--name", default="google-flights-daily", help="Schedule name.")
    parser.add_argument("--cron", default="0 8 * * *", help="Cron expression (default: daily at 08:00).")
    parser.add_argument("--timezone", default="UTC", help="IANA timezone (default: UTC).")
    parser.add_argument("--input", default="{}", help="Actor input as a JSON string.")
    parser.add_argument("--timeout", type=int, default=1800, help="Run timeout in seconds.")
    parser.add_argument(
        "--memory",
        type=int,
        default=2048,
        help="Memory in MB (default: 2048, matching actor.json).",
    )
    parser.add_argument("--max-charge", type=float, default=2.0, help="Max USD charge per run.")
    args = parser.parse_args()

    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise SystemExit("APIFY_TOKEN is not set. Export it or pass it in the environment.")

    payload = build_payload(args)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=30) as client:
        resp = client.post(API_URL, headers=headers, json=payload)

    if resp.status_code not in (200, 201):
        raise SystemExit(f"Failed to create schedule ({resp.status_code}): {resp.text}")

    data = resp.json().get("data", {})
    print("Schedule created:")
    print(f"  id:          {data.get('id')}")
    print(f"  name:        {data.get('name')}")
    print(f"  cron:        {data.get('cronExpression')} ({data.get('timezone')})")
    print(f"  next run at: {data.get('nextRunAt')}")
    print(f"  console:     https://console.apify.com/schedules/{data.get('id')}")


if __name__ == "__main__":
    main()
