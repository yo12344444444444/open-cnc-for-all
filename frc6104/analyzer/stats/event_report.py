"""Markdown rendering for the event-level statistics report."""
from __future__ import annotations

import datetime as dt
from statistics import mean
from typing import Any

from ..feedback.rules import Finding, findings_markdown
from .analysis import EventAnalysis, percentile_of


def _f(v: Any, nd: int = 1) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _table(header: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(_f(c) for c in r) + " |")
    return "\n".join(out)


FUEL_COMPONENTS = [
    "Hub Auto Fuel Count", "Hub Transition Fuel Count", "Hub First Active Shift Count",
    "Hub Second Active Shift Count", "Hub Endgame Fuel Count", "Hub Teleop Fuel Count", "Hub Total Fuel Count",
]


def key_findings(a: EventAnalysis) -> list[str]:
    t, r = a.team, a.ratings_qm
    n = len(r.teams)
    out: list[str] = []
    rk = a.tba_page.ranking_of(t) if a.tba_page else None
    tba_rank = int(rk["Rank"]) if rk else None
    s = a.schedule
    out.append(
        f"**Robot better than its record.** OPR {r.opr[t]:.1f} ranks {r.rank(t)}/{n} "
        f"(percentile {percentile_of(r.opr[t], list(r.opr.values())):.0f}), but {t} finished "
        f"{tba_rank if tba_rank else '?'}/{n} in the rankings at {a.record_qm}. OPR expected "
        f"{s['expected_wins']:.1f} wins."
    )
    out.append(
        f"**Very weak partners.** Partners averaged {s['partner_avg_opr']:.1f} OPR against an event "
        f"mean of {s['event_mean_opr']:.1f} ({s['partner_vs_event']:+.1f}). Opponents averaged "
        f"{s['opponent_avg_opr']:.1f} ({s['opponent_vs_event']:+.1f}). That is schedule difficulty "
        f"{s['sos_rank']}/{s['sos_rank_of']} (1 = hardest). {t}'s alliances scored "
        f"{s['mean_luck']:+.1f} points per match against the OPR prediction."
    )
    close = sorted([l for l in a.loss_needs if l.needed_vs_opr_ratio is not None and l.needed_vs_opr_ratio <= 1.5],
                   key=lambda l: l.gap)
    if close:
        txt = ", ".join(f"{l.short} (lost by {l.gap}; needed {l.needed_contribution:.0f} pts from {t}, "
                        f"{l.needed_vs_opr_ratio:.2f}x its OPR)" for l in close)
        out.append(f"**Winnable losses:** {txt}. The other losses were out of reach for {t} even with a very good match.")
    fuel = [row for row in a.copr_profile if row["component"] in FUEL_COMPONENTS and not row["all_zero"]]
    if fuel:
        worst = min(fuel, key=lambda x: x["percentile"])
        best = max(fuel, key=lambda x: x["percentile"])
        out.append(
            f"**Scoring profile (TBA COPR).** Weakest area: {worst['component']} {worst['value']:.1f} "
            f"(rank {worst['rank']}, event median {worst['median']:.1f}, best {worst['max']:.0f}). "
            f"Strongest area: {best['component']} {best['value']:.1f} (rank {best['rank']}, "
            f"percentile {best['percentile']:.0f})."
        )
    if a.tba_page and a.tba_page.alliances:
        picked = [x for al in a.tba_page.alliances for x in al[1:]]
        lower = [x for x in picked if x in r.opr and r.opr[x] < r.opr[t]]
        if lower and t not in [x for al in a.tba_page.alliances for x in al]:
            out.append(
                f"**Alliance selection:** {len(lower)} of {len(picked)} picked teams had a lower qual "
                f"OPR than {t} ({', '.join(str(x) for x in lower)}), and {t} was not picked. Rank and "
                "visibility mattered more than scoring output. Scouting outreach could have changed this."
            )
    tower = [row for row in a.copr_profile if "Tower" in row["component"]]
    if tower and all(row["all_zero"] for row in tower):
        out.append(
            "**No TOWER points at this event.** Every tower COPR and every 'Avg Tower' ranking value "
            "is 0. At this off-season the whole game was FUEL, so the endgame climb did not count here."
        )
    return out


def render_event_report(a: EventAnalysis, findings: list[Finding] | None = None) -> str:
    t, r = a.team, a.ratings_qm
    n = len(r.teams)
    L: list[str] = []
    L.append(f"# {t} at {a.event_key}: event statistics report")
    L.append("")
    L.append(f"_Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} by `python -m analyzer stats`. "
             "Sources: match CSV (scores), saved TBA event page (COPR, rankings, alliances), "
             "Statbotics v3 API (2026 EPA). Ratings below use qualification matches only unless noted._")
    L.append("")
    L.append("## Key findings")
    for i, k in enumerate(key_findings(a), 1):
        L.append(f"{i}. {k}")
    L.append("")

    e = a.epa.get(t)
    L.append(f"## {t} summary")
    rk = a.tba_page.ranking_of(t) if a.tba_page else None
    rows = [
        ["Qual record (from CSV scores)", f"{a.record_qm}" + ("" if a.record_from_scores_ok else " (does NOT match TBA)")],
        ["Qual record (TBA rankings)", a.tba_record or "n/a"],
        ["TBA rank", f"{rk['Rank']}/{n} (RS {rk['Ranking Score']}, avg match {rk['Avg Match']})" if rk else "n/a"],
        ["OPR", f"{r.opr[t]:.2f} (rank {r.rank(t, 'opr')}/{n}, percentile {percentile_of(r.opr[t], list(r.opr.values())):.0f})"],
        ["DPR (lower is better)", f"{r.dpr[t]:.2f} (rank by lowest {n + 1 - r.rank(t, 'dpr')}/{n})"],
        ["CCWM", f"{r.ccwm[t]:.2f} (rank {r.rank(t, 'ccwm')}/{n})"],
        ["OPR incl. playoffs", _f(a.ratings_all.opr.get(t) if a.ratings_all else None, 2)],
        ["Statbotics 2026 EPA", (f"{e.total:.2f} (world rank {e.world_rank}, percentile {100 * (e.world_percentile or 0):.1f}, "
                                 f"Israel rank {e.country_rank})" + (" **pre-season prior, no 2026 matches counted**" if e.is_prior_only else ""))
         if e and e.total is not None else "n/a"],
        ["Event mean OPR", f"{a.schedule['event_mean_opr']:.2f}"],
        ["OPR fit residual std (per alliance score)", f"{r.residual_std:.1f} pts"],
    ]
    L.append(_table(["Metric", "Value"], rows))
    L.append("")
    if e and e.breakdown:
        keys = ["auto_points", "teleop_points", "endgame_points", "auto_fuel", "transition_fuel", "first_shift_fuel",
                "second_shift_fuel", "endgame_fuel", "teleop_fuel", "total_fuel", "total_tower"]
        L.append("Statbotics EPA breakdown: " + ", ".join(f"{k} {e.breakdown[k]:.2f}" for k in keys if k in e.breakdown))
        L.append("")

    L.append(f"## {t} match by match (qualifications)")
    L.append("Predicted margins use the sum of each alliance's OPR, either in-sample or re-fitted without "
             "that match (LOO). The EPA margin is the Statbotics EPA sum scaled to this event "
             f"(k = {a.epa_scale.get('k', 1):.2f}). Luck = actual margin minus the in-sample OPR prediction. "
             f"Contribution = alliance score minus the partners' OPR, which is the most {t} could have "
             "added. Decisive = the team whose OPR distance from the event mean helped the winner most; "
             "'flip' means taking that away flips the predicted result.")
    L.append("")
    rows = []
    for m in a.matches:
        partners = ", ".join(f"{p.team} ({p.opr:.0f})" for p in m.partners)
        opps = ", ".join(f"{p.team} ({p.opr:.0f})" for p in m.opponents)
        rows.append([
            m.short, f"{m.color[0].upper()}{m.station}", partners, opps, f"{m.own_score}-{m.opp_score}", m.result,
            f"{m.margin:+d}", f"{m.pred_margin_opr:+.0f}", f"{m.pred_margin_opr_loo:+.0f}",
            "n/a" if m.pred_margin_epa_scaled is None else f"{m.pred_margin_epa_scaled:+.0f}",
            f"{100 * m.win_prob_opr:.0f}%", f"{m.luck:+.0f}", f"{m.contribution_est:.0f}", f"{m.contribution_vs_expected:+.0f}",
            f"{m.decisive_team}{' (flip)' if m.decisive_flips else ''}",
        ])
    L.append(_table(["Match", "Stn", "Partners (OPR)", "Opponents (OPR)", "Score", "W/L", "Margin", "Pred OPR",
                     "Pred LOO", "Pred EPA", "P(win)", "Luck", f"{t} contrib", "vs OPR", "Decisive"], rows))
    L.append("")
    epa_rows = []
    for m in a.matches:
        epa_rows.append([m.short, ", ".join(f"{p.team}: {_f(p.epa)}" for p in m.partners),
                         ", ".join(f"{p.team}: {_f(p.epa)}" for p in m.opponents), _f(m.pred_margin_epa_raw)])
    L.append("<details><summary>Partner/opponent Statbotics EPA per match</summary>\n")
    L.append(_table(["Match", "Partners EPA", "Opponents EPA", "Raw EPA margin"], epa_rows))
    L.append("\n</details>\n")

    L.append(f"## What {t} needed to win each loss")
    L.append(f"Needed contribution = {t}'s estimated contribution + points gap + 1. Ratio = needed / {t}'s OPR "
             f"({r.opr[t]:.1f}). FUEL is 1 point per ball in an active HUB, so the gap is also the number of extra balls needed.")
    L.append("")
    L.append(_table(["Match", "Lost by", "Est. contribution", "Needed", "Needed / OPR", "Verdict"],
                    [[l.short, l.gap, l.contribution_est, l.needed_contribution, l.needed_vs_opr_ratio, l.note] for l in a.loss_needs]))
    L.append("")

    s = a.schedule
    L.append("## Schedule strength")
    L.append(_table(["Metric", f"{t}", "Event"], [
        ["Avg partner OPR", s["partner_avg_opr"], s["event_mean_opr"]],
        ["Avg opponent OPR", s["opponent_avg_opr"], s["event_mean_opr"]],
        ["SOS index (3*opp avg - 2*partner avg)", s["sos_index"], s["sos_event_mean"]],
        ["SOS rank (1 = hardest)", f"{s['sos_rank']}/{s['sos_rank_of']}", ""],
        ["Expected wins (OPR win probability)", s["expected_wins"], ""],
        ["Actual wins", a.record_qm.wins, ""],
        ["Mean luck (pts/match)", s["mean_luck"], ""],
    ]))
    L.append("")

    if a.copr_profile:
        L.append(f"## {t} component OPR profile (from TBA)")
        L.append("Percentile is relative to all teams at the event. Components that are 0 for every team were not scored at this event.")
        L.append("")
        L.append(_table(["Component", f"{t}", "Rank", "Percentile", "Event median", "Event max"],
                        [[c["component"], c["value"], c["rank"] if not c["all_zero"] else "-",
                          c["percentile"] if not c["all_zero"] else "all 0", c["median"], c["max"]] for c in a.copr_profile]))
        L.append("")

    if findings is not None:
        L.append("## Stats-based feedback (rule engine)")
        L.append("These rules use statistics only. Run the video module for driving and mechanism feedback "
                 "based on movement.")
        L.append("")
        L.append(findings_markdown(findings, 3))

    L.append("## Event team table (ranked by qual OPR)")
    rows = []
    for row in a.team_table:
        mark = "**" if row["team"] == t else ""
        rows.append([row["opr_rank"], f"{mark}{row['team']}{mark}", row["name"][:28], row["opr"], row["dpr"], row["ccwm"],
                     row["opr_all"], row["epa"], row["epa_rank"], row["tba_rank"], row["record"],
                     row["auto_fuel_copr"], row["teleop_fuel_copr"]])
    L.append(_table(["#", "Team", "Name", "OPR", "DPR", "CCWM", "OPR all", "EPA", "EPA #", "TBA #", "W-L-T",
                     "Auto fuel", "Teleop fuel"], rows))
    L.append("")
    epa_vals = [row["epa"] for row in a.team_table if row["epa"] is not None]
    if e and e.total is not None and epa_vals:
        L.append(f"{t} EPA percentile at this event: {percentile_of(e.total, epa_vals):.0f} "
                 f"(EPA rank {[row for row in a.team_table if row['team'] == t][0]['epa_rank']}/{len(epa_vals)}).")
        L.append("")

    L.append("## Data checks and caveats")
    cc = a.crosscheck
    if cc.get("available"):
        L.append(f"- Our least-squares OPR matches TBA's published OPR for {cc['n']} teams: max |diff| "
                 f"{cc['max_abs_diff']:.2e}, correlation {cc['corr']:.6f}, identical ranking: {cc['same_ranking']}.")
    L.append(f"- W/L from CSV scores {'matches' if a.record_from_scores_ok else 'DOES NOT match'} the TBA rankings record ({a.tba_record}).")
    L.append(f"- EPA-to-event scale fit: k = {a.epa_scale.get('k', float('nan')):.3f}, correlation of alliance EPA sum vs "
             f"actual score {a.epa_scale.get('corr', float('nan')):.2f} over {int(a.epa_scale.get('n', 0))} alliances.")
    for w in a.warnings:
        L.append(f"- {w}")
    L.append(f"- With about 9 matches per team, a single OPR has a standard error of about "
             f"{r.residual_std / 3 ** 0.5:.0f} points. Treat small OPR differences as noise.")
    if a.team_events:
        evs = ", ".join(f"{d.get('event')} ({d.get('event_name')}, status {d.get('status')}, qual record "
                        f"{(d.get('record') or {}).get('qual', {}).get('wins', 0)}-{(d.get('record') or {}).get('qual', {}).get('losses', 0)})"
                        for d in a.team_events)
        L.append(f"- Statbotics lists these 2026 season events for {t}: {evs}.")
    L.append("")
    return "\n".join(L)


def summary_line(a: EventAnalysis) -> str:
    t, r = a.team, a.ratings_qm
    return (f"{t}: OPR {r.opr[t]:.2f} (#{r.rank(t)}/{len(r.teams)}), DPR {r.dpr[t]:.2f}, CCWM {r.ccwm[t]:.2f}, "
            f"record {a.record_qm}, mean luck {mean(m.luck for m in a.matches):+.1f}")
