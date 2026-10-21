# Google Flights Scraper API (FastAPI + Playwright + openpyxl)

> **Internal README.** The public Apify Store page uses `.actor/README.md`.
> Keep setup, architecture, CI and credential details here only. Never put
> tokens, webhook URLs or local-run commands in `.actor/README.md`.

Respect Google ToS. Prefer SerpApi/Amadeus/Duffel if available. No CAPTCHA bypass.

## Run
```powershell
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

## Use
```powershell
$H = @{"X-API-Key"="dev-key-123"}
$body = @{departure="BOM"; destination="DEL"; outbound_date="2026-12-01"; trip_type="one-way"; adults=1; cabin_class="economy"; currency="INR"; max_results=50} | ConvertTo-Json
$job = (Invoke-RestMethod -Uri http://localhost:8000/search -Method Post -Headers $H -Body $body -ContentType "application/json").job_id
Invoke-RestMethod -Uri "http://localhost:8000/status/$job" -Headers $H
Invoke-RestMethod -Uri "http://localhost:8000/results/$job`?limit=5" -Headers $H
Invoke-WebRequest -Uri "http://localhost:8000/download/$job" -Headers $H -OutFile flights.xlsx
```

Multi-city: send `legs:[{origin,destination,date}...]` + `trip_type:"multi-city"`.

## Tests (synthetic only, fast)
```powershell
$env:RATE_LIMIT_PER_MINUTE=1000; pytest -q
```
Live Playwright source only with `USE_PLAYWRIGHT_SOURCE=1` + explicit permission.
```powershell
$env:USE_PLAYWRIGHT_SOURCE=1; uvicorn app.main:app --port 8002
# then POST /search as above — one search at a time, ~25s per leg.
# Empty 0-result with legs_exhausted=false = transient bot-check; retry after 60s. Never cache [].
```

## Hard lessons encoded
See `app/services/collector.py`, `app/services/exporter.py`, `app/services/iata_resolver.py`, `app/config.py`.

---

## Apify Actor

This project also ships as an **Apify Actor** (Python + Playwright). The Actor wrapper lives in
`src/main.py` and reuses the same scraping engine in `app/`.

```
.actor/actor.json          # Actor metadata (name, version, build tag)
.actor/input_schema.json   # Console/API input form
.actor/dataset_schema.json # Dataset table view for scraped flights
Dockerfile                 # Built from apify/actor-python-playwright
src/__main__.py            # `python -m src` entry point
src/main.py                # Reads input, runs search, pushes results
.github/workflows/deploy.yml  # CI/CD: test -> push to Apify
```

### What it outputs

* **Dataset** – one row per flight (`airline`, `dep_airport`, `arr_airport`,
  `dep_time`, `arr_time`, `flight_date`, `duration`, `duration_min`, `stops`,
  `price`, `currency`, `booking_link`, …).
* **Key-value store**
  * `SUMMARY` – search metadata (totals, notes, timestamps).
  * `OUTPUT` – the rendered Excel workbook.

### Run locally

```powershell
pip install -r requirements.txt
$env:APIFY_TOKEN="<your-token>"     # optional, only needed to run on the platform
apify run                            # uses INPUT.json / .actor input
# or, without the CLI:
python -m src
```

## CI/CD (GitHub Actions -> Apify)

`.github/workflows/deploy.yml` runs on every push to `main` (and on manual dispatch):

1. **test** – installs dependencies and runs `pytest`.
2. **deploy** – pushes the Actor to Apify and builds it via
   [`apify/push-actor-action`](https://github.com/apify/push-actor-action).

### One-time setup

1. Create an Apify API token: **Apify Console → Settings → API & Integrations**.
2. Add it as a GitHub repository secret named `APIFY_TOKEN`:

   ```powershell
   gh secret set APIFY_TOKEN --repo <owner>/<repo>
   ```

   (or **Repo → Settings → Secrets and variables → Actions → New repository secret**).

That's it. Push to `main` and the Actor is deployed and built automatically. The Actor is
created on Apify under the name in `.actor/actor.json` (`google-flights-scraper`) on the first
push.

### Manual deploy (no CI)

```powershell
npm install -g apify-cli
apify login --token "<APIFY_TOKEN>"
apify push
```

---

## Monetization (pay per event)

Pricing is stored on Apify, not in `actor.json`. The Actor uses two synthetic
events, so no manual `Actor.charge` calls are needed:

| Event | Price | Charged |
|---|---|---|
| `apify-default-dataset-item` | $0.001/row | Once per row saved to the default dataset |
| `apify-actor-start` | $0.0025/GB | Once per run (2 events at the default 2 GB) |

> **Prerequisite:** complete **Actor → Publication → Payout billing** first.
> Apify returns `cannot-monetize-without-payout-billing-info` until your tax
> and payment details are set.

Set or inspect it with:

```powershell
$env:APIFY_TOKEN = "apify_api_..."
python scripts/setup_monetization.py --dry-run
python scripts/setup_monetization.py --apply
```

Or run **Actions → “Set Apify monetization” → Run workflow** and set `apply` to
`true`. The workflow uses the same `APIFY_TOKEN` secret as the deploy.

`src/main.py` checks the `ChargeResult` returned by `Actor.push_data`:

* `SUMMARY.billing` records `pay_per_event`, `rows_returned`, `rows_saved` and
  `rows_charged`.
* If the user's spending limit clips the dataset, the Excel `OUTPUT` is skipped
  so uncharged rows are not exposed through the workbook.

Memory is capped in `.actor/actor.json` (`minMemoryMbytes: 2048`,
`maxMemoryMbytes: 4096`, default 2048) to keep the start-event cost predictable.

---

## Features

### Result filters

Applied after merge/dedupe and before slicing (so `max_results` still holds):

| Input | Meaning |
|-------|---------|
| `airlines` | Keep flights whose airline matches any name (case-insensitive substring) |
| `max_price` | Keep flights at or below this total price |
| `max_price_per_person` | Keep flights whose price ÷ passengers is at or below this value |
| `max_duration_minutes` | Keep flights at or below this total duration |
| `departure_time_from` / `departure_time_to` | Departure-time window (`06:00`, `6:00 AM`, …) |

Google shows the total for all selected passengers. If a filter removes every
row, the Actor logs the parsed price range and returns the **unfiltered** results
with a `filter_warning` in `SUMMARY`, instead of silently producing an empty run.

### Sorting and relative dates

`sort_by` orders results by `google` (default), `price`, `duration`, `departure`
or `arrival`; unpriced/unparseable rows sort last.

`depart_days_ahead` (N days from the run day) and `trip_length_days` (return N
days later, switches to round-trip) keep scheduled searches from going stale.
Both are ignored for multi-city, whose legs carry explicit dates.

### Apify Proxy

Browser traffic is routed through **Apify Proxy** by default
(`proxyConfiguration: { "useApifyProxy": true }`). The Actor requests a proxy URL
from the SDK and passes it to Chromium. Set `useApifyProxy: false` to run directly
from the Actor's IP. This is the main lever against Google blocking datacenter IPs.

### Price history & alerts

When `trackPriceHistory` is enabled, the minimum price per route is stored in the
**`price-history`** named key-value store and compared with the previous run:

* `SUMMARY` gains `current_min_price`, `previous_min_price`,
  `price_change_percent`, `best_min_price` and `route_key`.
* If the price drops by at least `priceDropAlertPercent` (default 10%), a payload
  is POSTed to `alertWebhookUrl`.
* If the run throws and `alertOnFailure` is true, an `actor_failed` payload is sent
  to the same webhook.
* `alertWebhookFormat` picks the payload shape: `json` (Make/n8n/Zapier),
  `slack` (`{"text": ...}`) or `discord` (`{"content": ...}`).

### Scheduling

Create a native Apify schedule (runs even when your machine is off):

```powershell
$env:APIFY_TOKEN = "apify_api_..."
python scripts/setup_schedule.py `
  --actor-id 5R4NSePZNT57MAgRN `
  --cron "0 8 * * *" `
  --timezone "Asia/Kolkata" `
  --input '{"departure":"BOM","destination":"DEL","outbound_date":"2026-12-01"}'
```

Or use **Apify Console → Actor → Schedules** directly.

You can also create the schedule from GitHub without handling the token:
**Actions → “Create Apify schedule” → Run workflow** (cron, timezone, input JSON,
optional webhook URL). It uses the `APIFY_TOKEN` repository secret.

### QA matrix

Exercise the untested paths (round-trip, multi-city, business, nonstop, 500
results) against the deployed Actor:

```powershell
$env:APIFY_TOKEN = "apify_api_..."
python scripts/qa_matrix.py --actor-id 5R4NSePZNT57MAgRN
```

It prints a pass/fail table with dataset row counts, minimum prices and filter
warnings, and exits non-zero if any scenario returns no rows. QA runs set
`trackPriceHistory: false` so they never pollute real price history.
