"""Run a QA matrix of inputs against the deployed Apify Actor.

Usage:
    $env:APIFY_TOKEN = "apify_api_..."          # PowerShell
    python scripts/qa_matrix.py --actor-id arceus15~google-flights-scraper

    APIFY_TOKEN=apify_api_... python scripts/qa_matrix.py \
        --actor-id arceus15~google-flights-scraper

Each scenario is started on the Apify platform, awaited, and summarised with
status, dataset row count, minimum price, and whether a filter warning fired.
QA runs set ``trackPriceHistory: false`` so they never pollute real price data.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

import httpx

API = "https://api.apify.com/v2"

BASE_INPUT: dict[str, Any] = {
    "trip_type": "one-way",
    "cabin_class": "economy",
    "adults": 1,
    "children": 0,
    "infants": 0,
    "currency": "INR",
    "stops": "any",
    "max_results": 20,
    "force_fresh": True,
    "usePlaywrightSource": True,
    "trackPriceHistory": False,
}

FINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}


def scenarios(outbound: str, return_date: str) -> list[tuple[str, dict]]:
    return [
        ("one-way-1-adult", {
            "departure": "BOM", "destination": "DEL", "outbound_date": outbound,
        }),
        ("round-trip-1-adult", {
            "departure": "BOM", "destination": "DEL", "outbound_date": outbound,
            "trip_type": "round-trip", "return_date": return_date,
        }),
        ("multi-city-2-legs", {
            "trip_type": "multi-city",
            "legs": [
                {"origin": "BOM", "destination": "DEL", "date": outbound},
                {"origin": "DEL", "destination": "BOM", "date": return_date},
            ],
        }),
        ("business-cabin", {
            "departure": "BOM", "destination": "DEL", "outbound_date": outbound,
            "cabin_class": "business",
        }),
        ("nonstop-only", {
            "departure": "BOM", "destination": "DEL", "outbound_date": outbound,
            "stops": "nonstop",
        }),
        ("max-results-500", {
            "departure": "BOM", "destination": "DEL", "outbound_date": outbound,
            "max_results": 500,
        }),
        ("relative-dates-30d", {
            "departure": "BOM", "destination": "DEL",
            "depart_days_ahead": 30, "trip_length_days": 7,
        }),
    ]


class Client:
    def __init__(self, token: str, actor_id: str, timeout: float = 60.0) -> None:
        self.actor_id = actor_id
        self.http = httpx.Client(
            headers={"Authorization": f"Bearer {token}"}, timeout=timeout
        )

    def start(self, run_input: dict) -> dict:
        resp = self.http.post(
            f"{API}/acts/{self.actor_id}/runs",
            params={"build": "latest"},
            json=run_input,
        )
        resp.raise_for_status()
        return resp.json()["data"]

    def wait(self, run_id: str, poll: float, timeout: float) -> dict:
        deadline = time.time() + timeout
        data: dict = {}
        while time.time() < deadline:
            resp = self.http.get(f"{API}/actor-runs/{run_id}")
            resp.raise_for_status()
            data = resp.json()["data"]
            if data["status"] in FINAL_STATUSES:
                return data
            time.sleep(poll)
        raise TimeoutError(f"run {run_id} still {data.get('status')} after {timeout:.0f}s")

    def dataset_count(self, dataset_id: str) -> int:
        resp = self.http.get(f"{API}/datasets/{dataset_id}")
        resp.raise_for_status()
        return int(resp.json()["data"].get("itemCount", 0))

    def summary(self, store_id: str) -> dict:
        resp = self.http.get(f"{API}/key-value-stores/{store_id}/records/SUMMARY")
        if resp.status_code != 200:
            return {}
        return resp.json()

    def close(self) -> None:
        self.http.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="QA matrix for the flights Actor.")
    parser.add_argument(
        "--actor-id",
        default=os.getenv("APIFY_ACTOR_ID", "5R4NSePZNT57MAgRN"),
        help="Actor ID or username~actor-name slug.",
    )
    parser.add_argument("--outbound", default="2026-12-01")
    parser.add_argument("--return-date", default="2026-12-08")
    parser.add_argument("--run-timeout", type=float, default=1800)
    parser.add_argument("--poll", type=float, default=10)
    parser.add_argument("--only", default=None, help="Comma-separated scenario names.")
    args = parser.parse_args()

    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise SystemExit("APIFY_TOKEN is not set. Export it or pass it in the environment.")

    wanted = {s.strip() for s in args.only.split(",")} if args.only else None
    client = Client(token, args.actor_id)
    results: list[dict] = []

    try:
        for name, extra in scenarios(args.outbound, args.return_date):
            if wanted and name not in wanted:
                continue
            run_input = {**BASE_INPUT, **extra}
            print(f"\n=== {name} ===", flush=True)
            try:
                run = client.start(run_input)
                run_id = run["id"]
                print(f"run {run_id} started, waiting...", flush=True)
                run = client.wait(run_id, args.poll, args.run_timeout)
                rows = client.dataset_count(run["defaultDatasetId"])
                summary = client.summary(run["defaultKeyValueStoreId"])
                price_stats = summary.get("price_stats") or {}
                results.append({
                    "scenario": name,
                    "status": run["status"],
                    "rows": rows,
                    "min_price": price_stats.get("min_price"),
                    "warn": bool(summary.get("filter_warning")),
                    "run_id": run_id,
                    "error": None,
                })
            except Exception as exc:  # noqa: BLE001 - keep the matrix running
                results.append({
                    "scenario": name, "status": "ERROR", "rows": 0,
                    "min_price": None, "warn": False, "run_id": "-", "error": str(exc),
                })
    finally:
        client.close()

    print("\n\n=== QA matrix summary ===")
    header = f"{'scenario':<22}{'status':<12}{'rows':>6}{'min_price':>12}{'warn':>6}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['scenario']:<22}{r['status']:<12}{r['rows']:>6}"
            f"{str(r['min_price']):>12}{('yes' if r['warn'] else 'no'):>6}"
        )
        if r["error"]:
            print(f"  error: {r['error']}")

    failed = [r for r in results if r["status"] != "SUCCEEDED" or r["rows"] == 0]
    print(f"\n{len(results) - len(failed)}/{len(results)} scenarios returned rows.")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
