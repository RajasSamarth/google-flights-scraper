# Google Flights Scraper API (FastAPI + Playwright + openpyxl)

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

* **Dataset** – one row per flight (`airline`, `flight_no`, `dep_airport`, `arr_airport`,
  `dep_time`, `arr_time`, `flight_date`, `duration`, `stops`, `price`, `currency`,
  `booking_link`, …).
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
