"""Optional The Blue Alliance API v3 client. Used only when TBA_API_KEY is set."""
from __future__ import annotations

import os
from typing import Any

from .http_cache import JsonCache, fetch_many

BASE = "https://www.thebluealliance.com/api/v3"


def tba_key() -> str | None:
    k = os.environ.get("TBA_API_KEY", "").strip()
    return k or None


class TbaApi:
    def __init__(self, key: str | None = None, cache: JsonCache | None = None, refresh: bool = False):
        self.key = key or tba_key()
        self.cache = cache or JsonCache()
        self.refresh = refresh

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def get_many(self, paths: list[str]) -> dict[str, Any]:
        if not self.enabled:
            return {}
        urls = [f"{BASE}{p}" for p in paths]
        res = fetch_many(urls, self.cache, headers={"X-TBA-Auth-Key": self.key or ""}, refresh=self.refresh)
        return {p: res[u] for p, u in zip(paths, urls)}

    def event_bundle(self, event_key: str) -> dict[str, Any]:
        """Matches (with score breakdowns), OPRs, rankings and alliances for an event."""
        paths = [
            f"/event/{event_key}/matches",
            f"/event/{event_key}/oprs",
            f"/event/{event_key}/rankings",
            f"/event/{event_key}/alliances",
        ]
        return self.get_many(paths)
