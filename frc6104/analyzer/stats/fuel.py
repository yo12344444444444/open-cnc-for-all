"""FUEL (game-piece) statistics from official per-match breakdowns.

Official data gives FUEL counted in the alliance's active HUB per period, per alliance,
plus each robot's endgame tower level. To get per-TEAM numbers we fit component OPRs
(least squares, same solver as OPR) on each FUEL column and split every alliance's
real count between its three robots in proportion to their FUEL COPR. These per-team
per-match values are therefore ESTIMATES (exact at the alliance level).

"Scored BPS" here = estimated FUEL scored / seconds the alliance's HUB was active
(auto + transition + 2 active shifts + endgame by default). This is a match-average
scoring rate, not the instantaneous shooter rate. That one needs video (see video/shots.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean
from typing import Any

import numpy as np

from .matches import Match
from .opr import build_normal_equations, solve_normal

PERIODS = {
    "auto": ["Auto Fuel"],
    "transition": ["Transition Shift Fuel"],
    "shift1": ["Shift 1 Fuel"],
    "shift2": ["Shift 2 Fuel"],
    "shift3": ["Shift 3 Fuel"],
    "shift4": ["Shift 4 Fuel"],
    "endgame": ["Endgame Fuel"],
}
GROUPS = {
    "auto": ["auto"],
    "teleop": ["transition", "shift1", "shift2", "shift3", "shift4"],
    "endgame": ["endgame"],
    "total": list(PERIODS),
}


def _num(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0


def alliance_fuel(bd: dict[str, Any]) -> dict[str, float]:
    per = {p: sum(_num(bd.get(lbl)) for lbl in lbls) for p, lbls in PERIODS.items()}
    for g, ps in GROUPS.items():
        per[g] = sum(per[p] for p in ps)
    return per


def climb_levels(bd: dict[str, Any]) -> list[str]:
    return [str(bd.get(f"Robot {i} Endgame", "None")) for i in (1, 2, 3)]


@dataclass
class TeamMatchFuel:
    match: str
    team: int
    color: str
    est_fuel: dict[str, float]          # per period/group, estimated share of alliance FUEL
    alliance_fuel: dict[str, float]     # exact alliance FUEL per period/group
    share: float                        # fraction of alliance FUEL attributed to this team
    climb: str                          # endgame tower level for this robot (official)


@dataclass
class FuelStats:
    copr: dict[str, dict[int, float]]                 # group -> team -> FUEL COPR (ours)
    per_match: dict[str, list[TeamMatchFuel]]          # match key -> 6 entries
    per_team: dict[int, list[TeamMatchFuel]] = field(default_factory=dict)
    n_with_breakdown: int = 0
    active_seconds: float = 110.0

    def team_summary(self, team: int) -> dict[str, Any]:
        rows = self.per_team.get(team, [])
        if not rows:
            return {}
        tot = [r.est_fuel["total"] for r in rows]
        climbs = [r.climb for r in rows]
        climbed = [c for c in climbs if c not in ("None", "", "0")]
        return {
            "matches": len(rows),
            "fuel_copr": self.copr["total"].get(team),
            "auto_fuel_copr": self.copr["auto"].get(team),
            "teleop_fuel_copr": self.copr["teleop"].get(team),
            "endgame_fuel_copr": self.copr["endgame"].get(team),
            "est_fuel_per_match": mean(tot),
            "est_fuel_max": max(tot),
            "est_fuel_min": min(tot),
            "est_scored_bps": mean(tot) / self.active_seconds,
            "climb_rate": len(climbed) / len(climbs),
            "climbs": climbs,
            "avg_share_of_alliance_fuel": mean(r.share for r in rows),
        }


def compute_fuel_stats(matches: list[Match], breakdowns: dict[str, dict[str, dict[str, Any]]],
                       levels: tuple[str, ...] = ("qm",), active_seconds: float = 110.0) -> FuelStats:
    played = [m for m in matches if m.comp_level in levels and m.played and breakdowns.get(m.key)]
    teams = sorted({t for m in played for t in (*m.red, *m.blue)})
    idx = {t: i for i, t in enumerate(teams)}
    cols = list(PERIODS) + list(GROUPS)
    rows, tg = [], []
    for m in played:
        for color in ("red", "blue"):
            af = alliance_fuel(breakdowns[m.key][color])
            rows.append([idx[t] for t in m.teams(color)])
            tg.append([af[c] for c in cols])
    copr: dict[str, dict[int, float]] = {c: {} for c in cols}
    if rows:
        ata, atb = build_normal_equations(np.asarray(rows), np.asarray(tg, dtype=float), len(teams))
        x, _ = solve_normal(ata, atb)
        for j, c in enumerate(cols):
            copr[c] = {t: float(x[idx[t], j]) for t in teams}

    per_match: dict[str, list[TeamMatchFuel]] = {}
    per_team: dict[int, list[TeamMatchFuel]] = {}
    for m in matches:
        bd = breakdowns.get(m.key)
        if not bd or not m.played:
            continue
        entries = []
        for color in ("red", "blue"):
            af = alliance_fuel(bd[color])
            alliance = m.teams(color)
            w = np.array([max(copr["total"].get(t, 0.0), 0.0) for t in alliance])
            w = w / w.sum() if w.sum() > 0 else np.full(3, 1 / 3)
            levels_ = climb_levels(bd[color])
            for k, t in enumerate(alliance):
                # Split each period with that period's COPR when available, else total share.
                est = {}
                for c in cols:
                    wc = np.array([max(copr[c].get(tt, 0.0), 0.0) for tt in alliance])
                    wc = wc / wc.sum() if wc.sum() > 0 else w
                    est[c] = af[c] * float(wc[k])
                est["total"] = af["total"] * float(w[k])
                tmf = TeamMatchFuel(m.key, t, color, est, af, float(w[k]), levels_[k])
                entries.append(tmf)
                if m.comp_level in levels:
                    per_team.setdefault(t, []).append(tmf)
        per_match[m.key] = entries
    return FuelStats(copr=copr, per_match=per_match, per_team=per_team, n_with_breakdown=len(played),
                     active_seconds=active_seconds)
