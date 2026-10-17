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
