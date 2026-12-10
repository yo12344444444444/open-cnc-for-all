"""Tiny JSON-on-disk cache + concurrent HTTP GET helper."""
from __future__ import annotations

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import requests

from ..config import CACHE_DIR

USER_AGENT = "frc-match-analyzer/1.0 (python-requests)"


class JsonCache:
    def __init__(self, root: Path = CACHE_DIR, ttl_s: float | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.ttl_s = ttl_s

    def path(self, key: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", key).strip("_")[:120]
        digest = hashlib.sha1(key.encode()).hexdigest()[:8]
        return self.root / f"{safe}_{digest}.json"

    def get(self, key: str) -> Any | None:
        p = self.path(key)
        if not p.exists():
            return None
        if self.ttl_s is not None and time.time() - p.stat().st_mtime > self.ttl_s:
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def put(self, key: str, value: Any) -> None:
        p = self.path(key)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(value), encoding="utf-8")
        tmp.replace(p)


def cached_get_json(
    session: requests.Session,
    url: str,
    cache: JsonCache,
    headers: dict[str, str] | None = None,
    refresh: bool = False,
    timeout: float = 20.0,
    retries: int = 2,
) -> Any | None:
    if not refresh:
        hit = cache.get(url)
        if hit is not None:
            return hit
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = session.get(url, headers=headers, timeout=timeout)
            if r.status_code == 404:
                cache.put(url, {"__error__": 404})
                return {"__error__": 404}
            r.raise_for_status()
            data = r.json()
            cache.put(url, data)
            return data
        except (requests.RequestException, ValueError) as e:  # network or bad JSON
            last_err = e
            time.sleep(0.5 * (attempt + 1))
    return {"__error__": str(last_err)}


def fetch_many(
    urls: list[str],
    cache: JsonCache,
    headers: dict[str, str] | None = None,
    refresh: bool = False,
    max_workers: int = 12,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    adapter = requests.adapters.HTTPAdapter(pool_connections=max_workers, pool_maxsize=max_workers)
    session.mount("https://", adapter)

    def one(u: str) -> tuple[str, Any]:
        res = cached_get_json(session, u, cache, headers=headers, refresh=refresh)
        if progress:
            progress(u)
        return u, res

    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        return dict(ex.map(one, urls))
