"""Parse useful tables out of a saved The Blue Alliance event page.

Extracts (when present): the COPR JSON blob (`const coprs = JSON.parse('...')`), the
`copr-csv`, `team-list-csv` and `schedule-csv` textareas, the rankings table and the
alliance-selection table. Uses only the standard library (regex + html.unescape) so it
works on the static HTML without a browser.
"""
from __future__ import annotations

import csv
import html
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class TbaEventPage:
    coprs: dict[str, dict[int, float]] = field(default_factory=dict)
    team_names: dict[int, str] = field(default_factory=dict)
    rankings: list[dict[str, str]] = field(default_factory=list)
    alliances: list[list[int]] = field(default_factory=list)
    schedule_rows: list[dict[str, str]] = field(default_factory=list)

    @property
    def opr(self) -> dict[int, float]:
        return self.coprs.get("OPR", {})

    def ranking_of(self, team: int) -> dict[str, str] | None:
        for r in self.rankings:
            if r.get("Team") == str(team):
                return r
        return None


def _cells(row_html: str) -> list[str]:
    cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row_html, re.S)
    return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]


def _textarea(s: str, ident: str) -> str | None:
    m = re.search(rf'<textarea[^>]*id="{re.escape(ident)}"[^>]*>(.*?)</textarea>', s, re.S)
    return html.unescape(m.group(1)).strip() if m else None


def parse_event_html(source: str | Path) -> TbaEventPage:
    s = Path(source).read_text(encoding="utf-8", errors="replace") if Path(str(source)).exists() else str(source)
    page = TbaEventPage()

    m = re.search(r"const coprs = JSON\.parse\('(.*?)'\);", s, re.S)
    if m:
        blob = m.group(1)
        try:
            raw = json.loads(blob)
        except json.JSONDecodeError:
            raw = json.loads(blob.replace("\\'", "'"))
        page.coprs = {k: {int(t): float(v) for t, v in pairs} for k, pairs in raw.items()}
    else:
        txt = _textarea(s, "copr-csv")
        if txt:
            rows = list(csv.DictReader(io.StringIO(txt)))
            for col in rows[0].keys() if rows else []:
                if col == "team_number":
                    continue
                page.coprs[col] = {int(r["team_number"]): float(r[col]) for r in rows if r[col]}

    txt = _textarea(s, "team-list-csv")
    if txt:
        for r in csv.DictReader(io.StringIO(txt)):
            page.team_names[int(r["team_number"])] = r.get("team_name", "")

    txt = _textarea(s, "schedule-csv")
    if txt:
        page.schedule_rows = list(csv.DictReader(io.StringIO(txt)))

    i = s.find('id="rankingsTable"')
    if i >= 0:
        t = s[i : s.find("</table>", i)]
        rows = [_cells(r) for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)]
        rows = [r for r in rows if r]
        if rows:
            header = rows[0]
            page.rankings = [dict(zip(header, r)) for r in rows[1:] if len(r) == len(header)]

    i = s.find('id="event-alliances"')
    if i >= 0:
        chunk = s[i : s.find("</table>", i)]
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", chunk, re.S):
            c = _cells(r)
            if c and re.fullmatch(r"Alliance \d+", c[0]) and len(c) > 1:
                teams = [int(x) for x in re.findall(r"\b\d{1,5}\b", " ".join(c[1:]))]
                if teams:
                    page.alliances.append(teams)
    return page
