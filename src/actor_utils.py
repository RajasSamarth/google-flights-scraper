"""Pure helpers for the Actor wrapper.

Kept free of the Apify SDK so they can be unit-tested without the platform.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from urllib.parse import urlparse

_DISALLOWED = re.compile(r"[^A-Za-z0-9!\-_.'()]")


def record_key(route_key: str) -> str:
    """Build a valid Apify key-value store record key.

    Apify record keys are limited to 256 characters from
    ``[a-zA-Z0-9!-_.'()]``. Route keys contain ``@`` and ``|``, so replace
    disallowed characters and append a short hash to keep distinct routes
    distinct even after sanitization.
    """
    safe = _DISALLOWED.sub("-", route_key)
    digest = hashlib.sha1(route_key.encode("utf-8")).hexdigest()[:12]
    return f"{safe[:200]}-{digest}"


def apply_relative_dates(
    payload: dict,
    actor_input: dict,
    today: date | None = None,
) -> dict:
    """Resolve ``depart_days_ahead`` / ``trip_length_days`` into real dates.

    Relative dates keep scheduled runs searching ahead instead of a fixed date
    that eventually falls into the past. Multi-city searches are left untouched
    because each leg carries its own explicit date.
    """
    out = dict(payload)
    trip_type = out.get("trip_type") or actor_input.get("trip_type") or "one-way"
    if trip_type == "multi-city":
        return out

    days_ahead = actor_input.get("depart_days_ahead")
    trip_length = actor_input.get("trip_length_days")
    if days_ahead is None and trip_length is None:
        return out

    base = today or date.today()
    depart: date | None = None
    if days_ahead is not None:
        depart = base + timedelta(days=int(days_ahead))
        out["outbound_date"] = depart.isoformat()

    if trip_length is not None:
        if depart is None and out.get("outbound_date"):
            depart = date.fromisoformat(str(out["outbound_date"]))
        if depart is not None:
            out["return_date"] = (depart + timedelta(days=int(trip_length))).isoformat()
            out["trip_type"] = "round-trip"

    return out


def rows_to_export(
    flights: list[dict],
    charged_count: int,
    is_pay_per_event: bool,
) -> list[dict]:
    """Return only the rows the platform actually saved (and charged for).

    In pay-per-event mode ``Actor.push_data`` stops at the user's spending
    limit. The Excel workbook is built from the same result set, so it must be
    clipped to the charged rows; otherwise a user could set a tiny spending
    limit, receive no dataset rows, and still download every row from the
    workbook for free.
    """
    if not is_pay_per_event:
        return flights
    limit = max(0, min(int(charged_count), len(flights)))
    return flights[:limit]


def effective_format(url: str, fmt: str = "json") -> str:
    """Resolve the webhook payload shape, auto-detecting known providers.

    Discord and Slack incoming webhooks reject a generic payload with HTTP 400,
    so when the caller left the default (``json``) detect the provider from the
    URL. Explicit ``slack``/``discord`` values always win.
    """
    fmt = (fmt or "json").strip().lower()
    if fmt in ("slack", "discord"):
        return fmt
    host = (urlparse(url).hostname or "").lower()
    if "discord" in host or "/api/webhooks/" in url:
        return "discord"
    if "slack" in host:
        return "slack"
    return "json"
