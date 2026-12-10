"""OPR / DPR / CCWM via least squares on the (sparse) normal equations.

Each played match contributes two alliance rows. Row r has a 1 for each of the three
teams on the alliance; the target is that alliance's score (OPR), the opponent's score
(DPR) or the margin (CCWM). Instead of materialising the 2M x T design matrix we
accumulate A^T A (T x T) and A^T b directly from the 3-team index triples with
np.add.at, which is the sparse-normal-equation formulation and costs O(M) to build.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .matches import Match


@dataclass
class RatingResult:
    teams: list[int]
    opr: dict[int, float]
    dpr: dict[int, float]
    ccwm: dict[int, float]
    residual_std: float          # std of alliance-score residuals for the OPR fit
    n_matches: int
    rank_deficient: bool

    def rank(self, team: int, metric: str = "opr") -> int:
        d = getattr(self, metric)
        order = sorted(d, key=lambda t: -d[t])
        return order.index(team) + 1


def build_normal_equations(
    alliances: np.ndarray, targets: np.ndarray, n_teams: int
) -> tuple[np.ndarray, np.ndarray]:
    """alliances: (R, k) int team indices; targets: (R, C) -> (A^T A, A^T B)."""
    r, k = alliances.shape
    ata = np.zeros((n_teams, n_teams), dtype=np.float64)
    ii = np.repeat(alliances, k, axis=1).ravel()
    jj = np.tile(alliances, (1, k)).ravel()
    np.add.at(ata, (ii, jj), 1.0)
    atb = np.zeros((n_teams, targets.shape[1]), dtype=np.float64)
    np.add.at(atb, alliances.ravel(), np.repeat(targets, k, axis=0))
    return ata, atb


def solve_normal(ata: np.ndarray, atb: np.ndarray, ridge: float = 0.0) -> tuple[np.ndarray, bool]:
    n = ata.shape[0]
    rank_def = np.linalg.matrix_rank(ata) < n
    m = ata + ridge * np.eye(n) if ridge > 0 else ata
    if rank_def and ridge <= 0:
        x, *_ = np.linalg.lstsq(m, atb, rcond=None)  # minimum-norm solution
    else:
        x = np.linalg.solve(m, atb)
    return x, bool(rank_def)


def compute_ratings(
    matches: list[Match], levels: tuple[str, ...] = ("qm",), ridge: float = 0.0
) -> RatingResult:
    played = [m for m in matches if m.comp_level in levels and m.played]
    teams = sorted({t for m in played for t in (*m.red, *m.blue)})
    idx = {t: i for i, t in enumerate(teams)}
    rows, tg = [], []
    for m in played:
        rs, bs = float(m.red_score), float(m.blue_score)  # type: ignore[arg-type]
        rows.append([idx[t] for t in m.red])
        tg.append([rs, bs, rs - bs])
        rows.append([idx[t] for t in m.blue])
        tg.append([bs, rs, bs - rs])
    a = np.asarray(rows, dtype=np.int64)
    b = np.asarray(tg, dtype=np.float64)
    ata, atb = build_normal_equations(a, b, len(teams))
    x, rank_def = solve_normal(ata, atb, ridge)
    pred = x[a, 0].sum(axis=1)
    resid = b[:, 0] - pred
    dof = max(len(resid) - len(teams), 1)
    return RatingResult(
        teams=teams,
        opr={t: float(x[idx[t], 0]) for t in teams},
        dpr={t: float(x[idx[t], 1]) for t in teams},
        ccwm={t: float(x[idx[t], 2]) for t in teams},
        residual_std=float(np.sqrt((resid**2).sum() / dof)),
        n_matches=len(played),
        rank_deficient=rank_def,
    )
