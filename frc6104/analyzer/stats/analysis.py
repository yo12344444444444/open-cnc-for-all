"""Event-level analysis for one team: ratings, EPA, per-match breakdown, schedule, losses."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from statistics import mean, median
from typing import Any

import numpy as np

from .matches import Match, Record, event_teams, load_matches, team_record
from .opr import RatingResult, compute_ratings
from .statbotics import Statbotics, TeamEpa
from .tba_html import TbaEventPage, parse_event_html


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def percentile_of(value: float, values: list[float]) -> float:
    """Share of teams strictly below `value` (0..100), ties count half."""
    below = sum(v < value for v in values)
    equal = sum(v == value for v in values)
    return 100.0 * (below + 0.5 * max(equal - 1, 0)) / max(len(values) - 1, 1)


@dataclass
class TeamLine:
    team: int
    opr: float
    epa: float | None


@dataclass
class MatchBreakdown:
    key: str
    short: str
    color: str
    station: int
    partners: list[TeamLine]
    opponents: list[TeamLine]
    team_opr: float
    own_score: int
    opp_score: int
    margin: int
    result: str
    pred_margin_opr: float           # in-sample OPR sums (what TBA-style scouting sees)
    pred_margin_opr_loo: float       # OPR re-fitted without this match (honest forecast)
    pred_margin_epa_raw: float | None
    pred_margin_epa_scaled: float | None
    win_prob_opr: float
    luck: float                      # actual margin - OPR-predicted margin
    contribution_est: float          # own score - partners' OPR
    contribution_vs_expected: float  # contribution_est - team OPR (= alliance residual)
    decisive_team: int
    decisive_delta: float
    decisive_flips: bool
    partner_opr_sum: float
    opponent_opr_sum: float


@dataclass
class LossNeed:
    short: str
    gap: int
    contribution_est: float
    needed_contribution: float
    needed_vs_opr_ratio: float | None
    note: str


@dataclass
class EventAnalysis:
    team: int
    event_key: str
    year: int
    record_qm: Record
    record_from_scores_ok: bool
    tba_record: str | None
    ratings_qm: RatingResult
    ratings_all: RatingResult | None
    tba_page: TbaEventPage | None
    epa: dict[int, TeamEpa]
    epa_scale: dict[str, float]
    matches: list[MatchBreakdown]
    loss_needs: list[LossNeed]
    schedule: dict[str, Any]
    copr_profile: list[dict[str, Any]]
    team_table: list[dict[str, Any]]
    crosscheck: dict[str, Any]
    team_events: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)

    def stats_metrics(self) -> dict[str, Any]:
        """Flat metrics dict consumed by the feedback rules engine."""
        t = self.team
        r = self.ratings_qm
        n = len(r.teams)
        out: dict[str, Any] = {
            "stats.opr": r.opr[t],
            "stats.dpr": r.dpr[t],
            "stats.ccwm": r.ccwm[t],
            "stats.opr_rank": r.rank(t),
            "stats.n_teams": n,
            "stats.opr_percentile": percentile_of(r.opr[t], list(r.opr.values())),
            "stats.wins": self.record_qm.wins,
            "stats.losses": self.record_qm.losses,
            "stats.expected_wins": self.schedule.get("expected_wins"),
            "stats.sos_rank": self.schedule.get("sos_rank"),
            "stats.mean_luck": self.schedule.get("mean_luck"),
            "stats.mean_contribution_vs_expected": mean([m.contribution_vs_expected for m in self.matches]) if self.matches else 0.0,
            "stats.close_losses": sum(1 for l in self.loss_needs if l.gap <= 0.25 * max(abs(r.opr[t]), 1)),
        }
        e = self.epa.get(t)
        if e and e.total is not None:
            out["stats.epa"] = e.total
            out["stats.epa_world_percentile"] = (e.world_percentile or 0) * 100
        for row in self.copr_profile:
            key = "copr." + row["component"].lower().replace(" ", "_")
            out[key] = row["value"]
            out[key + ".percentile"] = row["percentile"]
            out[key + ".rank"] = row["rank"]
            out[key + ".median"] = row["median"]
            out[key + ".max"] = row.get("max")
        return out

    def to_json(self) -> dict[str, Any]:
        d = {
            "team": self.team,
            "event_key": self.event_key,
            "record_qm": str(self.record_qm),
            "record_from_scores_ok": self.record_from_scores_ok,
            "tba_record": self.tba_record,
            "opr": self.ratings_qm.opr,
            "dpr": self.ratings_qm.dpr,
            "ccwm": self.ratings_qm.ccwm,
            "opr_all": self.ratings_all.opr if self.ratings_all else None,
            "residual_std": self.ratings_qm.residual_std,
            "epa": {t: (e.total if e else None) for t, e in self.epa.items()},
            "epa_scale": self.epa_scale,
            "matches": [asdict(m) for m in self.matches],
            "loss_needs": [asdict(l) for l in self.loss_needs],
            "schedule": self.schedule,
            "copr_profile": self.copr_profile,
            "crosscheck": self.crosscheck,
            "warnings": self.warnings,
        }
        return d


# --------------------------------------------------------------------------- helpers

def fit_epa_scale(matches: list[Match], epa: dict[int, TeamEpa]) -> dict[str, float]:
    """Fit actual alliance score ~= k * sum(EPA). Statbotics EPA for 2026 is on the
    season's point scale; an off-season with different rules/scoring can be far off."""
    xs, ys = [], []
    for m in matches:
        if not m.played or m.comp_level != "qm":
            continue
        for c in ("red", "blue"):
            vals = [epa[t].total for t in m.teams(c) if t in epa and epa[t].total is not None]
            if len(vals) == 3:
                xs.append(sum(vals))
                ys.append(float(m.score(c)))  # type: ignore[arg-type]
    if len(xs) < 4:
        return {"k": 1.0, "corr": float("nan"), "n": float(len(xs))}
    x, y = np.asarray(xs), np.asarray(ys)
    k = float((x @ y) / (x @ x))
    corr = float(np.corrcoef(x, y)[0, 1])
    return {"k": k, "corr": corr, "n": float(len(xs)), "mean_actual": float(y.mean()), "mean_epa_sum": float(x.mean())}


def _loo_ratings(matches: list[Match], exclude_key: str) -> RatingResult:
    return compute_ratings([m for m in matches if m.key != exclude_key], levels=("qm",))


def _opr_or_mean(r: RatingResult, t: int) -> float:
    return r.opr.get(t, mean(r.opr.values()))


def build_match_breakdowns(
    team: int, matches: list[Match], ratings: RatingResult, epa: dict[int, TeamEpa], k_epa: float
) -> list[MatchBreakdown]:
    out: list[MatchBreakdown] = []
    sigma_margin = ratings.residual_std * math.sqrt(2.0)
    event_mean = mean(ratings.opr.values())
    for m in matches:
        if m.comp_level != "qm" or not m.played:
            continue
        color = m.alliance_of(team)
        if color is None:
            continue
        opp = "blue" if color == "red" else "red"
        loo = _loo_ratings(matches, m.key)
        partners = [t for t in m.teams(color) if t != team]
        opps = list(m.teams(opp))

        def line(t: int) -> TeamLine:
            e = epa.get(t)
            return TeamLine(t, round(ratings.opr[t], 2), e.total if e else None)

        own_sum = sum(ratings.opr[t] for t in m.teams(color))
        opp_sum = sum(ratings.opr[t] for t in opps)
        pred = own_sum - opp_sum
        pred_loo = sum(_opr_or_mean(loo, t) for t in m.teams(color)) - sum(_opr_or_mean(loo, t) for t in opps)
        e_own = [epa[t].total for t in m.teams(color) if t in epa and epa[t].total is not None]
        e_opp = [epa[t].total for t in opps if t in epa and epa[t].total is not None]
        epa_raw = (sum(e_own) - sum(e_opp)) if len(e_own) == 3 and len(e_opp) == 3 else None
        own, oth = int(m.score(color)), int(m.score(opp))  # type: ignore[arg-type]
        margin = own - oth
        res = "W" if margin > 0 else ("L" if margin < 0 else "T")
        partner_sum = sum(ratings.opr[t] for t in partners)
        contrib = own - partner_sum
        team_opr = ratings.opr[team]

        # decisive team: whose deviation from the event-average OPR helped the winner most
        winner = color if margin > 0 else opp
        best_t, best_d = team, -1e9
        for t in (*m.red, *m.blue):
            dev = ratings.opr[t] - event_mean
            d = dev if t in m.teams(winner) else -dev
            if d > best_d:
                best_t, best_d = t, d
        sign = 1 if winner == color else -1
        flips = (pred - sign * best_d) * sign <= 0 if margin != 0 else False

        out.append(
            MatchBreakdown(
                key=m.key, short=m.short, color=color, station=m.station(team) or 0,
                partners=[line(t) for t in partners], opponents=[line(t) for t in opps],
                team_opr=round(team_opr, 2), own_score=own, opp_score=oth, margin=margin, result=res,
                pred_margin_opr=round(pred, 1),
                pred_margin_opr_loo=round(pred_loo, 1),
                pred_margin_epa_raw=None if epa_raw is None else round(epa_raw, 1),
                pred_margin_epa_scaled=None if epa_raw is None else round(epa_raw * k_epa, 1),
                win_prob_opr=round(norm_cdf(pred / sigma_margin) if sigma_margin > 0 else 0.5, 3),
                luck=round(margin - pred, 1),
                contribution_est=round(contrib, 1),
                contribution_vs_expected=round(contrib - team_opr, 1),
                decisive_team=best_t, decisive_delta=round(best_d, 1), decisive_flips=bool(flips),
                partner_opr_sum=round(partner_sum, 1), opponent_opr_sum=round(opp_sum, 1),
            )
        )
    return out


def schedule_strength(team: int, matches: list[Match], ratings: RatingResult) -> dict[str, Any]:
    """Partner/opponent OPR for every team, expected wins from OPR, SOS rank."""
    sigma_margin = ratings.residual_std * math.sqrt(2.0)
    per_team: dict[int, dict[str, float]] = {}
    for t in ratings.teams:
        partners, opps, exp_w = [], [], 0.0
        for m in matches:
            if m.comp_level != "qm" or not m.played:
                continue
            c = m.alliance_of(t)
            if c is None:
                continue
            o = "blue" if c == "red" else "red"
            p_sum = sum(ratings.opr[x] for x in m.teams(c) if x != t)
            o_sum = sum(ratings.opr[x] for x in m.teams(o))
            partners.append(p_sum / 2.0)
            opps.append(o_sum / 3.0)
            exp_w += norm_cdf((p_sum + ratings.opr[t] - o_sum) / sigma_margin)
        per_team[t] = {
            "partner_avg": mean(partners), "opp_avg": mean(opps), "expected_wins": exp_w,
            # harder schedule = stronger opponents and weaker partners
            "sos": 3 * mean(opps) - 2 * mean(partners),
        }
    order = sorted(per_team, key=lambda x: -per_team[x]["sos"])
    me = per_team[team]
    ev_mean = mean(ratings.opr.values())
    return {
        "event_mean_opr": ev_mean,
        "partner_avg_opr": me["partner_avg"],
        "opponent_avg_opr": me["opp_avg"],
        "partner_vs_event": me["partner_avg"] - ev_mean,
        "opponent_vs_event": me["opp_avg"] - ev_mean,
        "sos_index": me["sos"],
        "sos_rank": order.index(team) + 1,
        "sos_rank_of": len(order),
        "expected_wins": me["expected_wins"],
        "sos_event_mean": mean(v["sos"] for v in per_team.values()),
    }


def loss_needs(team: int, mbs: list[MatchBreakdown], team_opr: float) -> list[LossNeed]:
    out = []
    for m in mbs:
        if m.result != "L":
            continue
        gap = -m.margin
        needed = m.contribution_est + gap + 1
        ratio = needed / team_opr if team_opr > 1 else None
        if ratio is None:
            note = "team OPR too small for a ratio"
        elif ratio <= 1.0:
            note = "winnable at 6104's normal level: partners/opponents under- or over-performed"
        elif ratio <= 1.5:
            note = "needed an above-average but realistic 6104 performance"
        elif ratio <= 2.5:
            note = "needed a career-best performance"
        else:
            note = "out of reach for 6104 alone: alliance was outclassed"
        out.append(LossNeed(m.short, gap, m.contribution_est, round(needed, 1), None if ratio is None else round(ratio, 2), note.replace("6104", str(team))))
    return out


def copr_profile(team: int, page: TbaEventPage | None) -> list[dict[str, Any]]:
    if not page or not page.coprs:
        return []
    rows = []
    for comp, d in page.coprs.items():
        if team not in d:
            continue
        vals = list(d.values())
        if max(abs(v) for v in vals) < 1e-9:
            rows.append({"component": comp, "value": 0.0, "rank": None, "percentile": None,
                         "median": 0.0, "max": 0.0, "all_zero": True})
            continue
        order = sorted(d, key=lambda t: -d[t])
        rows.append({
            "component": comp, "value": round(d[team], 2), "rank": order.index(team) + 1,
            "percentile": round(percentile_of(d[team], vals), 1), "median": round(median(vals), 2),
            "max": round(max(vals), 2), "all_zero": False,
        })
    return rows


def crosscheck_opr(ours: RatingResult, page: TbaEventPage | None) -> dict[str, Any]:
    if not page or not page.opr:
        return {"available": False}
    common = [t for t in ours.teams if t in page.opr]
    a = np.array([ours.opr[t] for t in common])
    b = np.array([page.opr[t] for t in common])
    diff = np.abs(a - b)
    worst = common[int(diff.argmax())]
    rank_a = {t: i for i, t in enumerate(sorted(common, key=lambda t: -ours.opr[t]))}
    rank_b = {t: i for i, t in enumerate(sorted(common, key=lambda t: -page.opr[t]))}
    return {
        "available": True, "n": len(common),
        "max_abs_diff": float(diff.max()), "mean_abs_diff": float(diff.mean()),
        "corr": float(np.corrcoef(a, b)[0, 1]), "worst_team": worst,
        "same_ranking": all(rank_a[t] == rank_b[t] for t in common),
    }


def build_team_table(ratings: RatingResult, ratings_all: RatingResult | None, epa: dict[int, TeamEpa],
                     page: TbaEventPage | None, matches: list[Match]) -> list[dict[str, Any]]:
    epa_vals = {t: e.total for t, e in epa.items() if e and e.total is not None}
    epa_order = sorted(epa_vals, key=lambda t: -epa_vals[t])
    rows = []
    for i, t in enumerate(sorted(ratings.teams, key=lambda x: -ratings.opr[x]), 1):
        rk = page.ranking_of(t) if page else None
        rec = team_record(matches, t)
        rows.append({
            "opr_rank": i, "team": t, "name": (page.team_names.get(t, "") if page else ""),
            "opr": ratings.opr[t], "dpr": ratings.dpr[t], "ccwm": ratings.ccwm[t],
            "opr_all": ratings_all.opr.get(t) if ratings_all else None,
            "epa": epa_vals.get(t), "epa_rank": (epa_order.index(t) + 1) if t in epa_vals else None,
            "tba_rank": int(rk["Rank"]) if rk else None, "record": str(rec),
            "auto_fuel_copr": page.coprs.get("Hub Auto Fuel Count", {}).get(t) if page else None,
            "teleop_fuel_copr": page.coprs.get("Hub Teleop Fuel Count", {}).get(t) if page else None,
        })
    return rows


# --------------------------------------------------------------------------- main entry

def analyze_event(
    team: int,
    matches_csv: str | Path,
    event_html: str | Path | None = None,
    event_key: str = "",
    year: int = 2026,
    include_all_levels: bool = True,
    statbotics: Statbotics | None = None,
    use_statbotics: bool = True,
) -> EventAnalysis:
    matches = load_matches(matches_csv)
    warnings: list[str] = []
    page = parse_event_html(event_html) if event_html and Path(event_html).exists() else None

    rec = team_record(matches, team)
    tba_rec = None
    ok = True
    if page and (rk := page.ranking_of(team)):
        tba_rec = rk.get("Record (W-L-T)")
        if tba_rec and tba_rec != str(rec):
            ok = False
            warnings.append(f"W/L from CSV scores ({rec}) does not match TBA rankings ({tba_rec}).")

    ratings_qm = compute_ratings(matches, levels=("qm",))
    ratings_all = compute_ratings(matches, levels=("qm", "ef", "qf", "sf", "f")) if include_all_levels else None
    if ratings_qm.rank_deficient:
        warnings.append("Qualification design matrix is rank deficient; used minimum-norm least squares.")

    epa: dict[int, TeamEpa] = {}
    team_events: list[dict[str, Any]] = []
    if use_statbotics:
        sb = statbotics or Statbotics()
        epa = sb.team_years(event_teams(matches), year)
        team_events = sb.team_events(team, year)
        errs = [t for t, e in epa.items() if e.error]
        if errs:
            warnings.append(f"Statbotics returned no EPA for {len(errs)} teams: {errs[:10]}")
        prior = [t for t, e in epa.items() if e.is_prior_only]
        if prior:
            warnings.append(
                f"Statbotics EPA for {len(prior)}/{len(epa)} teams has never been updated by a played "
                "2026 match (record count 0, EPA == start value): it is a pre-season prior, not a "
                "measured rating. Treat EPA-based predictions as weak."
            )
    scale = fit_epa_scale(matches, epa) if epa else {"k": 1.0, "corr": float("nan"), "n": 0.0}
    if epa and scale.get("n", 0) >= 4 and abs(scale["k"] - 1) > 0.5:
        warnings.append(
            f"Event scores are {scale['k']:.2f}x the Statbotics EPA scale (mean alliance score "
            f"{scale.get('mean_actual', 0):.0f} vs mean EPA sum {scale.get('mean_epa_sum', 0):.0f}); "
            "EPA margins are shown raw and rescaled."
        )

    mbs = build_match_breakdowns(team, matches, ratings_qm, epa, scale["k"])
    sched = schedule_strength(team, matches, ratings_qm)
    sched["mean_luck"] = mean(m.luck for m in mbs) if mbs else 0.0
    needs = loss_needs(team, mbs, ratings_qm.opr[team])

    return EventAnalysis(
        team=team, event_key=event_key, year=year, record_qm=rec, record_from_scores_ok=ok,
        tba_record=tba_rec, ratings_qm=ratings_qm, ratings_all=ratings_all, tba_page=page, epa=epa,
        epa_scale=scale, matches=mbs, loss_needs=needs, schedule=sched,
        copr_profile=copr_profile(team, page),
        team_table=build_team_table(ratings_qm, ratings_all, epa, page, matches),
        crosscheck=crosscheck_opr(ratings_qm, page), team_events=team_events, warnings=warnings,
    )
