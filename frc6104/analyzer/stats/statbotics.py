"""Statbotics v3 client (no key needed) with on-disk caching and concurrent requests."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .http_cache import JsonCache, fetch_many

BASE = "https://api.statbotics.io/v3"


@dataclass
class TeamEpa:
    team: int
    name: str = ""
    total: float | None = None
    breakdown: dict[str, float] = field(default_factory=dict)
    world_rank: int | None = None
    world_percentile: float | None = None
    country_rank: int | None = None
    record_count: int = 0
    is_prior_only: bool = False      # EPA never updated by a played match (start == current)
    error: str | None = None

    def get(self, key: str) -> float | None:
        return self.breakdown.get(key)


def _parse_team_year(team: int, d: Any) -> TeamEpa:
    if not isinstance(d, dict) or "__error__" in d:
        return TeamEpa(team=team, error=str(d.get("__error__") if isinstance(d, dict) else d))
    epa = d.get("epa") or {}
    ranks = (epa.get("ranks") or {})
    total_rank = ranks.get("total") or {}
    stats = epa.get("stats") or {}
    rec = (d.get("record") or {})
    count = int(rec.get("count") or 0)
    total = epa.get("total_points")
    prior = count == 0 and stats.get("start") is not None and abs((stats.get("start") or 0) - (total or 0)) < 1e-9
    return TeamEpa(
        team=team,
        name=d.get("name", ""),
        total=float(total) if total is not None else None,
        breakdown={k: float(v) for k, v in (epa.get("breakdown") or {}).items() if isinstance(v, (int, float))},
        world_rank=total_rank.get("rank"),
        world_percentile=total_rank.get("percentile"),
        country_rank=(ranks.get("country") or {}).get("rank"),
        record_count=count,
        is_prior_only=bool(prior),
    )


class Statbotics:
    def __init__(self, cache: JsonCache | None = None, refresh: bool = False, workers: int = 12, offline: bool = False):
        self.cache = cache or JsonCache()
        self.refresh = refresh
        self.workers = workers
        self.offline = offline

    def _fetch(self, urls: list[str]) -> dict[str, Any]:
        if self.offline:
            return {u: (self.cache.get(u) or {"__error__": "offline, not cached"}) for u in urls}
        return fetch_many(urls, self.cache, refresh=self.refresh, max_workers=self.workers)

    def team_years(self, teams: list[int], year: int) -> dict[int, TeamEpa]:
        urls = {t: f"{BASE}/team_year/{t}/{year}" for t in teams}
        res = self._fetch(list(urls.values()))
        return {t: _parse_team_year(t, res.get(u)) for t, u in urls.items()}

    def team_events(self, team: int, year: int) -> list[dict[str, Any]]:
        url = f"{BASE}/team_events?team={team}&year={year}"
        d = self._fetch([url])[url]
        return d if isinstance(d, list) else []

    def event(self, key: str) -> dict[str, Any] | None:
        url = f"{BASE}/event/{key}"
        d = self._fetch([url])[url]
        return d if isinstance(d, dict) and "__error__" not in d else None
