"""Match schedule/results loading and simple per-team records."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

LEVEL_ORDER = {"qm": 0, "ef": 1, "qf": 2, "sf": 3, "f": 4}


@dataclass(frozen=True)
class Match:
    key: str
    comp_level: str
    match_number: int
    set_number: int
    red: tuple[int, int, int]
    blue: tuple[int, int, int]
    red_score: int | None
    blue_score: int | None
    scheduled_date: str = ""
    scheduled_time: str = ""

    @property
    def played(self) -> bool:
        return self.red_score is not None and self.blue_score is not None and self.red_score >= 0

    @property
    def short(self) -> str:
        if self.comp_level == "qm":
            return f"qm{self.match_number}"
        return f"{self.comp_level}{self.set_number}m{self.match_number}"

    def alliance_of(self, team: int) -> str | None:
        if team in self.red:
            return "red"
        if team in self.blue:
            return "blue"
        return None

    def teams(self, color: str) -> tuple[int, int, int]:
        return self.red if color == "red" else self.blue

    def score(self, color: str) -> int | None:
        return self.red_score if color == "red" else self.blue_score

    def station(self, team: int) -> int | None:
        color = self.alliance_of(team)
        return None if color is None else self.teams(color).index(team) + 1

    def winner(self) -> str | None:
        if not self.played:
            return None
        if self.red_score > self.blue_score:  # type: ignore[operator]
            return "red"
        if self.blue_score > self.red_score:  # type: ignore[operator]
            return "blue"
        return "tie"


def _int_or_none(s: str) -> int | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _team(s: str) -> int:
    return int(str(s).strip().replace("frc", ""))


def load_matches(path: str | Path) -> list[Match]:
    out: list[Match] = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = row.get("key") or row.get("match_key") or ""
            out.append(
                Match(
                    key=key,
                    comp_level=row["comp_level"],
                    match_number=int(row["match_number"]),
                    set_number=int(row.get("set_number") or 1),
                    red=tuple(_team(row[f"red{i}"]) for i in (1, 2, 3)),  # type: ignore[arg-type]
                    blue=tuple(_team(row[f"blue{i}"]) for i in (1, 2, 3)),  # type: ignore[arg-type]
                    red_score=_int_or_none(row.get("red_score", "")),
                    blue_score=_int_or_none(row.get("blue_score", "")),
                    scheduled_date=row.get("scheduled_date", ""),
                    scheduled_time=row.get("scheduled_time", ""),
                )
            )
    out.sort(key=lambda m: (LEVEL_ORDER.get(m.comp_level, 9), m.set_number, m.match_number))
    return out


@dataclass
class Record:
    wins: int = 0
    losses: int = 0
    ties: int = 0
    matches: list[str] = field(default_factory=list)

    @property
    def played(self) -> int:
        return self.wins + self.losses + self.ties

    def __str__(self) -> str:
        return f"{self.wins}-{self.losses}-{self.ties}"


def team_record(matches: list[Match], team: int, levels: tuple[str, ...] = ("qm",)) -> Record:
    rec = Record()
    for m in matches:
        if m.comp_level not in levels or not m.played:
            continue
        color = m.alliance_of(team)
        if color is None:
            continue
        rec.matches.append(m.short)
        w = m.winner()
        if w == "tie":
            rec.ties += 1
        elif w == color:
            rec.wins += 1
        else:
            rec.losses += 1
    return rec


def event_teams(matches: list[Match]) -> list[int]:
    teams: set[int] = set()
    for m in matches:
        teams.update(m.red)
        teams.update(m.blue)
    return sorted(teams)
