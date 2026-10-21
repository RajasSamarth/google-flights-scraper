"""Pure helpers for the Actor wrapper.

Kept free of the Apify SDK so they can be unit-tested without the platform.
"""
from __future__ import annotations

import hashlib
import re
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
