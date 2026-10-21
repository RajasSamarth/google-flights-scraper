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
- Airline, flight number, departure/arrival time, duration, stops, layovers and price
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

## Pricing suggestion

The Actor is currently **not monetized**. Anyone can run it from the Store for
free (they still pay Apify platform usage). To charge for it, enable
**Publishing → Monetization**.

Benchmark against the existing Google Flights Actors before picking a model:

| Model | Suggested starting point |
|---|---|
| Pay per result | ~$1.00–$2.00 per 1,000 flight rows |
| Rental | ~$10–$25 per day |

A browser-based Actor costs more compute per run than a pure-HTTP scraper, so
set a **minimum charge per run** or a per-result price that covers proxy and
browser time. Review Apify's pricing docs for the current options.

## Source code & privacy

- **Apify hides Actor source by default.** Leave **Hide source files from Actor
  detail** checked under Publishing → Display information.
- An Actor built from a **private GitHub repository cannot be published as open
  source**, so the repo stays private either way.
- The public page uses `.actor/README.md`. The root `README.md` is internal and
  is not shown when `.actor/README.md` exists.
- Never put `APIFY_TOKEN`, webhook URLs, `.env` values or local-run commands in
  `.actor/README.md` or the input schema.
- **Hiding the source prevents copying, not free usage.** A public Store Actor is
  runnable by anyone unless you enable monetization or keep it private/unlisted.

## Legal note

Google Flights data is subject to Google's terms. Publishing a public Actor that
resells raw Google data is a grey area. Lower-risk options:

- Keep the Actor private and use it internally (lead-gen, analysis, alerts).
- Publish a service around the data (alerts, reports) rather than raw dumps.
- Check the Apify Store content policy before submitting.
