"""Per-match score breakdowns scraped from public TBA match pages (no API key needed).

Each page has a "Detailed Results" table: <red value> | <label> | <blue value>. For 2026
REBUILT that includes FUEL per period (Auto, Transition, Shift 1-4, Endgame), tower points,
per-robot endgame tower level, fouls and RP. Parsed results are cached as JSON, and pages
are fetched concurrently, so a full event (~70 pages) takes a few seconds once and is then instant.
"""
from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import requests

from .http_cache import USER_AGENT, JsonCache

PAGE = "https://www.thebluealliance.com/match/{key}"


def _cell_text(c: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()


def parse_breakdown(page_html: str) -> dict[str, dict[str, Any]]:
    """Return {"red": {label: value}, "blue": {label: value}}; numbers become int/float."""
    i = page_html.find("match-breakdown")
    if i < 0:
        return {}
    seg = page_html[i: page_html.find("</table>", i)]
    out: dict[str, dict[str, Any]] = {"red": {}, "blue": {}}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", seg, re.S):
        cells = [_cell_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) != 3 or not cells[1]:
            continue
        label = cells[1]
        for color, raw in (("red", cells[0]), ("blue", cells[2])):
            v: Any = raw
            if re.fullmatch(r"-?\d+", raw):
                v = int(raw)
            elif re.fullmatch(r"-?\d+\.\d+", raw):
                v = float(raw)
            elif re.fullmatch(r"\+?\d+ RP", raw):
                v = int(raw.split()[0].lstrip("+"))
            out[color][label] = v
    return out


def fetch_breakdowns(keys: list[str], cache: JsonCache | None = None, refresh: bool = False,
                     workers: int = 12) -> dict[str, dict[str, dict[str, Any]]]:
    cache = cache or JsonCache()
    sess = requests.Session()
    sess.headers["User-Agent"] = USER_AGENT

    def one(key: str) -> tuple[str, dict]:
        ck = f"tba_match_breakdown/{key}"
        if not refresh and (hit := cache.get(ck)) is not None:
            return key, hit
        try:
            r = sess.get(PAGE.format(key=key), timeout=20)
            r.raise_for_status()
            bd = parse_breakdown(r.text)
        except requests.RequestException:
            return key, {}
        if bd:
            cache.put(ck, bd)
        return key, bd

    with ThreadPoolExecutor(workers) as ex:
        return dict(ex.map(one, keys))
