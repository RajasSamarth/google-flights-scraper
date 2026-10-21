"""BusinessDataSource protocol + Synthetic + Playwright implementations.

Respects Google ToS: polite pauses, headless, no CAPTCHA bypass,
blocks images/fonts, sets locale+UA, dismisses consent.
Prefer SerpApi/Amadeus/Duffel when keys are present (stub hook).
"""
from __future__ import annotations

import asyncio
import logging
import os
import random
import re
from datetime import date
from typing import Protocol
from urllib.parse import unquote, urlparse

from app.models import FlightRecord, Leg

log = logging.getLogger(__name__)

# Lesson 4: only trust paired price+currency, duration via regex. Never bare numbers.
PRICE_PAIRED_RE = re.compile(
    r"(?P<cur>[A-Z]{3}|₹|\$|€|£|¥)\s*(?P<amt>[\d,]+(?:\.\d{1,2})?)"
    r"|(?P<amt2>[\d,]+(?:\.\d{1,2})?)\s*(?P<cur2>[A-Z]{3}|₹|\$|€|£|¥)"
)
DURATION_RE = re.compile(r"(?:(?P<h>\d+)\s*h(?:r|our)?s?)?\s*(?:(?P<m>\d+)\s*m(?:in)?s?)?", re.I)
CURRENCY_SYMBOL = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY"}
CURRENCY_WORDS = {
    "indian rupees": "INR", "indian rupee": "INR", "rupees": "INR", "rupee": "INR",
    "us dollars": "USD", "us dollar": "USD", "dollars": "USD",
    "euros": "EUR", "euro": "EUR", "pounds": "GBP", "british pounds": "GBP",
    "yen": "JPY", "dirhams": "AED", "aed": "AED",
}
# Live aria-label with price: "From 7035 Indian rupees. Nonstop flight with Air India. Leaves ... at 11:15 AM ... arrives ... at 1:35 PM ... Total duration 2 hr 20 min. Select flight"
ARIA_RE = re.compile(
    r"From\s+(?P<price>[\d,]+)\s+(?P<curwords>[A-Za-z ]+?)\.\s*"
    r"(?P<stops>Nonstop|(?P<stopn>\d+)\s*stops?)[^\.]*?with\s+(?P<airline>[^\.]+?)\.\s*"
    r"Leaves.*?at\s+(?P<dep>\d{1,2}:\d{2}\s*[AP]M).*?arrives.*?at\s+(?P<arr>\d{1,2}:\d{2}\s*[AP]M).*?"
    r"Total duration\s+(?P<dur>[\d\w\s]+?)\.",
    re.I | re.S,
)
# Same card when Google has no price yet: no "From X" prefix. Keep the row with
# price=None + price_missing=True instead of dropping it (never silent skip).
ARIA_NOPRICE_RE = re.compile(
    r"(?P<stops>Nonstop|(?P<stopn>\d+)\s*stops?)[^\.]*?flight with\s+(?P<airline>[^\.]+?)\.\s*"
    r"Leaves.*?at\s+(?P<dep>\d{1,2}:\d{2}\s*[AP]M).*?arrives.*?at\s+(?P<arr>\d{1,2}:\d{2}\s*[AP]M).*?"
    r"Total duration\s+(?P<dur>[\d\w\s]+?)\.",
    re.I | re.S,
)
TIME_RE = re.compile(r"(\d{1,2}:\d{2}\s*[AP]M)", re.I)


def _proxy_settings() -> dict | None:
    """Build a Playwright proxy dict from APIFY_PROXY_URL (set by the Actor).

    The Apify SDK returns a URL like ``http://user:pass@proxy.apify.com:8000``.
    Playwright wants the server, username and password separately.
    """
    raw = (os.getenv("APIFY_PROXY_URL") or "").strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if not parsed.hostname:
        return None
    server = f"{parsed.scheme or 'http'}://{parsed.hostname}"
    if parsed.port:
        server += f":{parsed.port}"
    settings: dict = {"server": server}
    if parsed.username:
        settings["username"] = unquote(parsed.username)
    if parsed.password:
        settings["password"] = unquote(parsed.password)
    return settings


def _build_record(*, airline: str, dep_time: str | None, arr_time: str | None,
                  dur_raw: str | None, stops: int, price: float | None,
                  currency: str | None, leg: Leg, params: dict) -> FlightRecord | None:
    if not airline:
        return None
    dur_label, dur_min = parse_duration(dur_raw)
    return FlightRecord(
        airline=airline, flight_no=None,
        dep_airport=leg.origin, arr_airport=leg.destination,
        dep_time=dep_time, arr_time=arr_time, flight_date=leg.date,
        duration=dur_label, duration_min=dur_min,
        stops=stops, layovers=None,
        price=price, currency=currency or params.get("currency"),
        cabin_class=params.get("cabin_class"), trip_type=params.get("trip_type"),
        booking_link=None,
        detail_status="Skipped", detail_failed=True, price_missing=price is None,
    )


def parse_aria_label(label: str, leg: Leg, params: dict) -> FlightRecord | None:
    """Parse Google Flights card aria-label. Keeps price-less rows (flagged)."""
    if not label or not ("flight with" in label or "flight" in label):
        return None
    m = ARIA_RE.search(label)
    if m:
        try:
            price = float(m.group("price").replace(",", ""))
        except ValueError:
            price = None
        curwords = m.group("curwords").strip().lower()
        currency = CURRENCY_WORDS.get(curwords, params.get("currency", "USD"))
        stop_txt = (m.group("stops") or "").lower()
        stops = 0 if "nonstop" in stop_txt else int(m.group("stopn") or 0)
        return _build_record(
            airline=re.sub(r"\s+", " ", m.group("airline")).strip(),
            dep_time=re.sub(r"\s+", " ", m.group("dep")).strip().upper(),
            arr_time=re.sub(r"\s+", " ", m.group("arr")).strip().upper(),
            dur_raw=m.group("dur"), stops=stops, price=price,
            currency=currency, leg=leg, params=params)
    n = ARIA_NOPRICE_RE.search(label)  # price unavailable — keep row, flag it
    if n:
        stop_txt = (n.group("stops") or "").lower()
        stops = 0 if "nonstop" in stop_txt else int(n.group("stopn") or 0)
        return _build_record(
            airline=re.sub(r"\s+", " ", n.group("airline")).strip(),
            dep_time=re.sub(r"\s+", " ", n.group("dep")).strip().upper(),
            arr_time=re.sub(r"\s+", " ", n.group("arr")).strip().upper(),
            dur_raw=n.group("dur"), stops=stops, price=None,
            currency=params.get("currency"), leg=leg, params=params)
    return None


def parse_price_paired(raw: str | None, expected_currency: str) -> tuple[float | None, str | None, bool]:
    """Returns (amount, currency, trusted). Untrusted if no paired currency found."""
    if not raw:
        return None, None, False
    m = PRICE_PAIRED_RE.search(str(raw))
    if not m:
        return None, None, False
    cur = m.group("cur") or m.group("cur2")
    amt = m.group("amt") or m.group("amt2")
    if not amt:
        return None, None, False
    if cur in CURRENCY_SYMBOL:
        cur = CURRENCY_SYMBOL[cur]
    cur = str(cur).upper()
    # Trust pair exists; flag mismatch but keep value (caller decides price_missing)
    try:
        return float(amt.replace(",", "")), cur, True
    except ValueError:
        return None, None, False


def parse_duration(raw: str | None) -> tuple[str | None, int | None]:
    if not raw:
        return None, None
    m = DURATION_RE.search(str(raw))
    if not m or not (m.group("h") or m.group("m")):
        return None, None
    h = int(m.group("h") or 0)
    mi = int(m.group("m") or 0)
    total = h * 60 + mi
    if total <= 0:
        return None, None
    label = f"{h}h {mi}m" if h else f"{mi}m"
    return label, total


class BusinessDataSource(Protocol):
    async def search_leg(self, leg: Leg, params: dict) -> tuple[list[FlightRecord], dict]:
        """Scrape one leg to exhaustion. Returns (records, meta{feeds, feed_exhausted})."""
        ...

    async def enrich(self, record: FlightRecord) -> FlightRecord:
        """Open flight deep-link in own tab for baggage/fees. 0 retries; fallback flags."""
        ...


class SyntheticDataSource:
    """Deterministic fake for tests. total_available=87, patterned missing, fail_on_page."""

    def __init__(self, total_available: int = 87, fail_on_page: int | None = None):
        self.total_available = total_available
        self.fail_on_page = fail_on_page

    async def search_leg(self, leg: Leg, params: dict) -> tuple[list[FlightRecord], dict]:
        airlines = ["IndiGo", "Air India", "Vistara", "SpiceJet", "Akasa"]
        recs: list[FlightRecord] = []
        # Simulate two feeds: top (10) + other (rest) — collector merges.
        top_n = min(10, self.total_available)
        other_n = self.total_available - top_n
        idx = 0
        for feed, n in (("top", top_n), ("other", other_n)):
            for i in range(n):
                idx += 1
                page = idx // 20
                if self.fail_on_page is not None and page == self.fail_on_page:
                    continue  # simulate tab/page failure -> gap, flagged downstream
                missing_price = (idx % 9 == 0)  # patterned missing fields
                missing_no = (idx % 13 == 0)
                price = None if missing_price else 4500 + (idx * 137) % 20000
                recs.append(FlightRecord(
                    airline=airlines[idx % len(airlines)],
                    flight_no=None if missing_no else f"{airlines[idx % len(airlines)][:2].upper()}-{1000 + idx}",
                    dep_airport=leg.origin, arr_airport=leg.destination,
                    dep_time=f"{6 + (idx % 12):02d}:{(idx * 7) % 60:02d}",
                    arr_time=f"{8 + (idx % 12):02d}:{(idx * 11) % 60:02d}",
                    flight_date=leg.date,
                    duration=f"{2 + idx % 5}h {(idx * 13) % 60}m", duration_min=120 + (idx * 13) % 300,
                    stops=idx % 3, layovers="" if idx % 3 == 0 else "DEL",
                    price=price, currency=params.get("currency", "INR"),
                    cabin_class=params.get("cabin_class", "economy"),
                    trip_type=params.get("trip_type", "one-way"),
                    booking_link=f"https://example.com/book/{leg.origin}{leg.destination}{idx}",
                    detail_status="Skipped", detail_failed=True, price_missing=missing_price,
                    scraped_at=date.today().isoformat(),
                ))
        meta = {"feeds": ["top", "other"], "feed_exhausted": True}
        return recs, meta

    async def enrich(self, record: FlightRecord) -> FlightRecord:
        # Synthetic enrich always succeeds unless price missing (stays flagged).
        record.detail_status = "Complete"
        record.detail_failed = False
        return record


class PlaywrightFlightsSource:
    """Live Google Flights source. Requires explicit USE_PLAYWRIGHT_SOURCE=1."""

    def __init__(self, headless: bool = True):
        self.headless = headless

    def _browser_args(self) -> dict:
        return {
            "headless": self.headless,
            "locale": "en-US",
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
        }

    async def _new_page(self, p, url: str):
        launch_kwargs: dict = {"headless": self.headless}
        proxy = _proxy_settings()
        if proxy:
            launch_kwargs["proxy"] = proxy
            log.info("Launching browser through proxy %s", proxy.get("server"))
        browser = await p.chromium.launch(**launch_kwargs)
        ctx = await browser.new_context(locale="en-US", user_agent=self._browser_args()["user_agent"])
        # Polite: block images/fonts to reduce load.
        await ctx.route("**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}", lambda r: r.abort())
        page = await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        # Consent dismiss (best-effort, no bypass).
        for label in ("Accept all", "I agree", "Accept"):
            try:
                btn = page.get_by_role("button", name=label)
                if await btn.count() > 0:
                    await btn.first.click(timeout=2000)
                    break
            except Exception:
                pass
        return browser, page

    def _search_url(self, leg: Leg, params: dict) -> str:
        # Keep URL query clean: "flights from {origin} to {dest} on {date}".
        # Embedding cabin/trip/passenger words in q= breaks Google Flights search engine
        # and defaults back to the homepage. Specific settings are selected via the UI dropdowns.
        curr = params.get("currency", "USD")
        q = f"flights from {leg.origin} to {leg.destination} on {leg.date}"
        import urllib.parse
        return "https://www.google.com/travel/flights?" + urllib.parse.urlencode(
            {"q": q, "hl": "en", "gl": "us", "curr": curr}
        )

    async def _select_trip_type(self, page, trip_type: str) -> None:
        """Select Trip Type ('One way', 'Round trip', 'Multi-city') from top dropdown."""
        try:
            target_label = "One way" if trip_type == "one-way" else ("Round trip" if trip_type == "round-trip" else "Multi-city")
            curr_trip_btn = None
            for name in ("Round trip", "One way", "Multi-city"):
                loc = page.locator("div[role='combobox'], button").filter(has_text=name)
                if await loc.count() > 0:
                    curr_trip_btn = loc.first
                    break
            if curr_trip_btn:
                current_text = (await curr_trip_btn.inner_text()).strip()
                if target_label.lower() not in current_text.lower():
                    await curr_trip_btn.click(timeout=3000)
                    await page.wait_for_timeout(600)
                    opt = page.locator("li[role='option'], div[role='option']").filter(has_text=target_label).first
                    if await opt.count() > 0:
                        await opt.click(timeout=3000)
                        log.info("Selected trip type: %s", target_label)
                        await page.wait_for_timeout(2000)
        except Exception as e:
            log.warning("Trip type dropdown selection failed (best-effort): %s", e)

    async def _select_cabin_class(self, page, cabin: str) -> None:
        """Select Cabin Class ('Economy', 'Premium economy', 'Business', 'First') from top dropdown."""
        try:
            cabin_map = {
                "economy": "Economy",
                "premium": "Premium economy",
                "business": "Business",
                "first": "First",
            }
            target_cabin = cabin_map.get((cabin or "economy").lower(), "Economy")
            curr_cabin_btn = None
            for name in ("Economy", "Premium economy", "Business", "First"):
                loc = page.locator("div[role='combobox'], button").filter(has_text=name)
                if await loc.count() > 0:
                    curr_cabin_btn = loc.first
                    break
            if curr_cabin_btn:
                current_cabin = (await curr_cabin_btn.inner_text()).strip()
                if target_cabin.lower() != current_cabin.lower():
                    await curr_cabin_btn.click(timeout=3000)
                    await page.wait_for_timeout(600)
                    opt = page.locator("li[role='option'], div[role='option']").filter(has_text=target_cabin).first
                    if await opt.count() > 0:
                        await opt.click(timeout=3000)
                        log.info("Selected cabin class: %s", target_cabin)
                        await page.wait_for_timeout(2500)
        except Exception as e:
            log.warning("Cabin class dropdown selection failed (best-effort): %s", e)

    async def _select_passengers(self, page, params: dict) -> None:
        """Configure passenger counts (adults, children, infants) in the passenger dialog."""
        try:
            adults = int(params.get("adults", 1))
            children = int(params.get("children", 0))
            infants = int(params.get("infants", 0))
            if adults == 1 and children == 0 and infants == 0:
                return  # Default is already 1 adult

            pax_btn = page.locator("button[aria-label*='passenger' i], [role='button'][aria-label*='passenger' i]").first
            if await pax_btn.count() > 0:
                await pax_btn.click(timeout=3000)
                await page.wait_for_timeout(800)
                dialog = page.get_by_role("dialog", name="Number of passengers")
                if await dialog.count() == 0:
                    dialog = page.locator("[aria-label*='Number of passengers' i]").first

                # Adults (page starts with 1 adult)
                for _ in range(max(0, adults - 1)):
                    add_a = dialog.locator("button[aria-label*='Add adult' i]").first
                    if await add_a.count() > 0:
                        await add_a.click(timeout=2000)
                        await page.wait_for_timeout(200)

                # Children
                for _ in range(max(0, children)):
                    add_c = dialog.locator("button[aria-label*='Add child' i]").first
                    if await add_c.count() > 0:
                        await add_c.click(timeout=2000)
                        await page.wait_for_timeout(200)

                # Infants
                for _ in range(max(0, infants)):
                    add_i = dialog.locator("button[aria-label*='Add infant in seat' i], button[aria-label*='Add infant' i]").first
                    if await add_i.count() > 0:
                        await add_i.click(timeout=2000)
                        await page.wait_for_timeout(200)

                # Click Done
                done_btn = dialog.locator("button:has-text('Done')").first
                if await done_btn.count() > 0:
                    await done_btn.click(timeout=2000)
                    log.info("Configured passengers: %dA, %dC, %dI", adults, children, infants)
                    await page.wait_for_timeout(2500)
        except Exception as e:
            log.warning("Passenger dialog selection failed (best-effort): %s", e)

    async def _exhaust_results(self, page) -> dict:
        """Click every 'View more/Show more' variant until list stops growing.

        Why the old loop missed rows: the results live in a scrollable container,
        not the window — page.mouse.wheel alone never reached the button, and
        is_visible() was False while it was below the fold. Fix: scroll the
        button into view inside its container before every click, try all label
        variants, and stop only after the card count is stable twice.
        """
        names = ("View more flights", "Show more flights", "View more", "Show more")
        last_count, stable_rounds, clicks = -1, 0, 0
        for _ in range(12):
            try:
                count = await page.locator("[aria-label*='Select flight']").count()
            except Exception:
                count = -1
            if count == last_count:
                stable_rounds += 1
            else:
                stable_rounds = 0
            last_count = count
            clicked = False
            for name in names:
                try:
                    btn = page.get_by_role("button", name=name)
                    if await btn.count() == 0:
                        continue
                    first = btn.first
                    try:
                        await first.scroll_into_view_if_needed(timeout=4000)
                    except Exception:
                        pass
                    try:
                        if not await first.is_visible():
                            continue
                    except Exception:
                        pass
                    await first.click(timeout=5000)
                    clicks += 1
                    clicked = True
                    break
                except Exception:
                    continue
            # Scroll the results container (and window fallback) so more cards render.
            try:
                await page.evaluate(
                    """() => {
                        const main = document.querySelector("[role='main']");
                        const scroller = main ? main.closest("div[class*='scroll'], div[style*='overflow']") : null;
                        (scroller || main || document.scrollingElement).scrollBy(0, 5000);
                        window.scrollBy(0, 3000);
                    }""")
            except Exception:
                try:
                    await page.mouse.wheel(0, 4000)
                except Exception:
                    pass
            await page.wait_for_timeout(2200)
            if not clicked and stable_rounds >= 2:
                break
        try:
            final = await page.locator("[aria-label*='Select flight']").count()
        except Exception:
            final = last_count
        return {"view_more_clicks": clicks, "aria_nodes": final}

    async def _diagnose_empty_page(self, page, leg) -> None:
        """Log why a page yielded no flights (consent, captcha, slow render)."""
        try:
            title = await page.title()
            html = await page.content()
            lowered = html.lower()
            signals = [
                marker
                for marker in (
                    "unusual traffic",
                    "recaptcha",
                    "not a robot",
                    "before you continue",
                    "consent.google",
                    "sorry/index",
                )
                if marker in lowered
            ]
            log.warning(
                "No flights parsed for %s: title=%r url=%s html=%d bytes signals=%s",
                leg, title, page.url, len(html), signals or "none",
            )
        except Exception as exc:  # diagnostics must never break the scrape
            log.warning("Empty-page diagnostics failed for %s: %s", leg, exc)

    async def search_leg(self, leg: Leg, params: dict) -> tuple[list[FlightRecord], dict]:
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise RuntimeError("playwright not installed. pip install playwright && playwright install chromium") from e
        recs: list[FlightRecord] = []
        feeds_done: list[str] = []
        search_url = self._search_url(leg, params)
        async with async_playwright() as p:
            browser, page = await self._new_page(p, search_url)
            try:
                await page.wait_for_timeout(6000)  # polite render wait
                # Directly access and configure the Google Flights top dropdowns:
                # 1. Trip type (one-way / round-trip)
                await self._select_trip_type(page, params.get("trip_type", "one-way"))
                # 2. Cabin class (economy / premium / business / first)
                await self._select_cabin_class(page, params.get("cabin_class", "economy"))
                # 3. Passenger counts (adults, children, infants)
                await self._select_passengers(page, params)
                # Wait for cards to reload with the chosen dropdown settings
                await page.wait_for_timeout(3500)
                # Residential proxies add latency: give results time to render
                # before parsing instead of silently returning zero rows.
                try:
                    await page.wait_for_selector(
                        "[aria-label*='Select flight'], [aria-label*='flight with']",
                        timeout=20000,
                    )
                except Exception:
                    pass
                exhaust = await self._exhaust_results(page)
                # Primary: structured aria-labels ("flight with" / "Select flight").
                # Price-less cards are KEPT with price_missing=True (flagged, never dropped).
                try:
                    handles = await page.query_selector_all("[aria-label*='flight with'], [aria-label*='Select flight']")
                    for h in handles:
                        try:
                            label = await h.get_attribute("aria-label")
                        except Exception:
                            continue
                        r = parse_aria_label(label or "", leg, params)
                        if r:
                            r.booking_link = search_url
                            recs.append(r)
                    if recs:
                        feeds_done.append("select-flight-cards")
                except Exception as e:
                    log.warning("aria-label feed failed for %s: %s", leg, e)
                # Fallback: main-text rows (Top + Other merged) if aria yields nothing.
                # Also keeps price-less rows when a card has times/duration but no paired price.
                if not recs:
                    try:
                        main = await page.query_selector("[role='main']")
                        text = (await main.inner_text()) if main else ""
                        for chunk in (text or "").split("Select flight"):
                            price, cur, trusted = parse_price_paired(chunk, params.get("currency", "USD"))
                            dur, dur_min = parse_duration(chunk)
                            times = TIME_RE.findall(chunk)
                            has_flight_shape = bool(dur) or len(times) >= 2 or ("nonstop" in chunk.lower()) or ("stop" in chunk.lower() and "flight" in chunk.lower())
                            if not trusted and not has_flight_shape:
                                continue
                            recs.append(FlightRecord(
                                airline=None, flight_no=None,
                                dep_airport=leg.origin, arr_airport=leg.destination,
                                dep_time=(times[0].upper() if len(times) > 0 else None),
                                arr_time=(times[1].upper() if len(times) > 1 else None),
                                flight_date=leg.date,
                                duration=dur, duration_min=dur_min,
                                stops=None, layovers=None,
                                price=price, currency=cur or params.get("currency"),
                                cabin_class=params.get("cabin_class"),
                                trip_type=params.get("trip_type"),
                                booking_link=search_url,
                                detail_status="Skipped", detail_failed=True,
                                price_missing=price is None,
                            ))
                        if recs:
                            feeds_done.append("main-text-fallback")
                    except Exception as e:
                        log.warning("Fallback feed failed for %s: %s", leg, e)
                if not recs:
                    await self._diagnose_empty_page(page, leg)
                if not feeds_done:
                    feeds_done.append("empty")
                log.info("Leg %s exhausted: %s (clicks=%s nodes=%s recs=%d)",
                         leg, feeds_done, exhaust.get("view_more_clicks"), exhaust.get("aria_nodes"), len(recs))
                await asyncio.sleep(1 + random.random())  # polite pause
            finally:
                await browser.close()
        exhausted = any(f in feeds_done for f in ("select-flight-cards", "main-text-fallback"))
        return recs, {"feeds": feeds_done, "feed_exhausted": exhausted}

    async def enrich(self, record: FlightRecord) -> FlightRecord:
        # List view already carries airline+times+price+duration (trusted pair).
        # Flight_no/baggage live in expandable detail pane (no stable deep-link),
        # so mark list snapshot Complete when core fields exist — never silent drop.
        # Lesson 3/7: no click choreography here; 0 retries.
        try:
            if record.price is not None and record.airline and record.dep_time and record.arr_time:
                record.detail_status = "Complete"
                record.detail_failed = False
                record.price_missing = False
            else:
                record.detail_status = "Skipped"
                record.detail_failed = True
        except Exception as e:
            log.warning("Enrich failed: %s", e)
            record.detail_failed = True
            record.detail_status = "Skipped"
        return record
