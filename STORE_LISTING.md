# Apify Store listing — Google Flights Scraper

Copy/paste these into **Apify Console → Actor → Publication**. Nothing here is
applied automatically.

---

## Title

Google Flights Scraper

## Short description (min. 30 chars, max. 160)

Scrape live Google Flights prices, airlines, times, durations and stops for
one-way, round-trip and multi-city trips. Filters, price history and Excel export.

## Categories

- Travel
- Scrapers

## Full description

```markdown
Scrape live flight results from Google Flights in a structured, analysis-ready format.

**What you get**
- Airline, departure/arrival time, duration, stops and total price
- One-way, round-trip and multi-city itineraries
- Economy, premium economy, business and first
- Multiple passengers (adults, children, infants)
- Short-lived result cache to keep repeat runs cheap, plus a "force fresh" switch

**Built-in filters** (applied after deduplication, before the result limit)
- Airline name
- Max total price and max price per person
- Max duration
- Departure-time window

**Automation**
- Run on an Apify schedule to watch a route every day
- Price history is persisted per route, with min / previous / best price and %
  change in the run summary
- Optional webhook alerts on price drops and run failures (generic JSON, Slack or
  Discord)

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
  "max_results": 50
}
```

**Notes**
- Google shows the total price for all selected passengers. Use
  `max_price_per_person` if you want a per-seat budget.
- Prices and availability change constantly; treat results as a snapshot.
- Use responsibly and respect Google's terms of service.
```

## Pricing suggestion

Start with **pay per result** and benchmark the market before publishing:

| Model | Suggested starting point |
|---|---|
| Pay per result | ~$0.50–$1.50 per 1,000 flight rows |
| Rental | ~$10–$25 per day |

Also set a **minimum charge per run** so tiny runs still cover browser/proxy
cost. Review Apify's pricing docs for the current options.

## Legal note

Google Flights data is subject to Google's terms. Publishing a public Actor that
resells raw Google data is a grey area. Lower-risk options:

- Keep the Actor private and use it internally (lead-gen, analysis, alerts).
- Publish a service around the data (alerts, reports) rather than raw dumps.
- Check the Apify Store content policy before submitting.
