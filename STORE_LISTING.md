# Apify Store listing — Google Flights Scraper

Two different files control the public page:

| File | Purpose |
|---|---|
| `.actor/README.md` | **The public Store README.** Apify reads this before the root `README.md`. It must contain no setup, architecture, CI, credential or local-run details. |
| `README.md` (root) | Internal developer documentation. Stays in the private repo only. |
| `STORE_LISTING.md` (this file) | Copy/paste text for the Publication tab: title, description, categories, pricing, privacy. |

Copy/paste the sections below into **Apify Console → Actor → Publication**.

---

## Title

Google Flights Scraper — Prices, Multi-City & Excel

## Short description (min. 30 chars, max. 160)

Scrape live Google Flights prices for one-way, round-trip and multi-city trips.
Airline, price and duration filters, price-drop alerts and Excel export.

## Categories

- Travel
- Scrapers

## Full description

```markdown
Scrape live flight results from Google Flights in a structured, analysis-ready format.

**What you get**
- Airline, departure/arrival time, duration, stops and price
- One-way, round-trip and multi-city searches
- Economy, premium economy, business and first
- Multiple passengers (adults, children, infants)
- A formatted Excel workbook on every run, plus the usual Apify dataset and API

**Built-in filters** (applied after deduplication, before the result limit)
- Airline name
- Max total price and max price per person
- Max duration
- Departure-time window
- Sort by price, duration, departure or arrival

**Automation**
- Run on an Apify schedule to watch a route every day
- Relative dates (`depart_days_ahead`, `trip_length_days`) keep scheduled searches current
- Price history is persisted per route, with min / previous / best price and % change in the run summary
- Optional webhook alerts on price drops and run failures (generic JSON, Slack or Discord)

**Outputs**
- Dataset with one row per flight
- `SUMMARY` record with search metadata, price statistics and any filter warning
- `OUTPUT` record with an Excel workbook

**Example input**
```json
{
  "departure": "BOM",
  "destination": "DEL",
  "outbound_date": "2026-12-01",
  "trip_type": "one-way",
  "cabin_class": "economy",
  "adults": 1,
  "currency": "INR",
  "max_results": 50,
  "sort_by": "price"
}
```

**Notes**
- Google shows the total price for all selected passengers. Use
  `max_price_per_person` if you want a per-seat budget.
- If filters remove every row, the Actor returns the unfiltered results plus a
  `filter_warning`, instead of an empty run.
- Prices and availability change constantly; treat results as a snapshot.
- Use responsibly and respect Google's terms of service.
```

## Pricing

Primary event: **`apify-default-dataset-item`** — **$0.001 per flight row**
(=$1 per 1,000 rows).

| Event | Price | Notes |
|---|---|---|
| Flight result | $0.001 | Primary event; charged per row saved to the default dataset |
| Actor start | $0.0025 per GB | ~$0.005 for the default 2 GB run; charged once per run |

A 100-row run costs about **$0.11**. A 500-row run costs about **$0.51**.
That is roughly half the **$2 per 1,000 rows** charged by the leading Google
Flights Actor, with a similar ~$0.005 start fee.

> **Before the first attempt:** Apify requires payout billing info. Complete
> **Actor → Publication → Payout billing** (tax and payment details). Until
> then the API returns `cannot-monetize-without-payout-billing-info`.

Set the pricing with the manual workflow (uses the `APIFY_TOKEN` secret):

**Actions → “Set Apify monetization” → Run workflow**

- `result_price`: `0.001`
- `start_price`: `0.0025`
- `apply`: `true`

Or locally:

```powershell
$env:APIFY_TOKEN = "apify_api_..."
python scripts/setup_monetization.py --apply
```

The script prints the current pricing first and is safe to re-run. Apify may
reject pricing changes made too frequently; wait a few minutes and retry if
that happens.

The per-result price also covers the Excel workbook and price-history tracking.
If a user's **Maximum charge** cap is reached mid-run, the Actor stops saving
rows and skips the Excel export, so uncharged rows are never exposed.

## Source code & privacy

- **Apify hides Actor source by default.** Leave **Hide source files from Actor
  detail** checked under Publishing → Display information.
- An Actor built from a **private GitHub repository cannot be published as open
  source**, so the repo stays private either way.
- The public page uses `.actor/README.md`. The root `README.md` is internal and
  is not shown when `.actor/README.md` exists.
- Never put `APIFY_TOKEN`, webhook URLs, `.env` values or local-run commands in
  `.actor/README.md` or the input schema.
- **Hiding the source prevents copying, not free usage.** Monetization is now
  configured with per-result pricing; without it, a public Store Actor is
  runnable for free.

## Legal note

Google Flights data is subject to Google's terms. Publishing a public Actor that
resells raw Google data is a grey area. Lower-risk options:

- Keep the Actor private and use it internally (lead-gen, analysis, alerts).
- Publish a service around the data (alerts, reports) rather than raw dumps.
- Check the Apify Store content policy before submitting.
