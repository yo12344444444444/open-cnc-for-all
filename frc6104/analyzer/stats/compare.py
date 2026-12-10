"""Team-vs-team comparison tables + charts: official FUEL data merged with video metrics.

Columns are tagged by source:
  [official]  exact, from TBA match breakdowns / rankings
  [est]       estimated from official data (component OPR split of alliance FUEL)
  [video]     measured from match footage (blank until videos have been analysed)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import mean, median
from typing import Any

from .fuel import FuelStats
from .matches import Match
from .opr import RatingResult
from .statbotics import TeamEpa

ACCENT, MUTED, INK, INK2 = "#257de0", "#c8c8c8", "#191919", "#666666"

VIDEO_KEYS = ["avg_speed", "p90_speed", "max_speed", "moving_pct", "shots", "bps_burst", "bps_match",
              "cycle_median_s", "bursts", "distance"]


def load_video_results(out_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out_dir.glob("video_*.json"))]


def video_by_team(results: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Aggregate per-robot video metrics over all analysed matches (identified robots only)."""
    acc: dict[int, dict[str, list]] = {}
    units: dict[int, str] = {}
    for r in results:
        for rob in r["robots"]:
            if not rob.get("team"):
                continue
            d = acc.setdefault(int(rob["team"]), {k: [] for k in VIDEO_KEYS + ["cycle_times_s"]})
            for k in VIDEO_KEYS:
                if rob.get(k) is not None:
                    d[k].append(rob[k])
            d["cycle_times_s"].extend(rob.get("cycle_times_s") or [])
            units[int(rob["team"])] = rob.get("unit", "px")
    out = {}
    for t, d in acc.items():
        row: dict[str, Any] = {"video_matches": len(d["avg_speed"]), "unit": units[t]}
        for k in VIDEO_KEYS:
            if d[k]:
                row[k] = max(d[k]) if k == "max_speed" else mean(d[k])
        cyc = d["cycle_times_s"]
        row["cycle_median_s"] = median(cyc) if cyc else row.get("cycle_median_s")
        row["cycle_best_s"] = min(cyc) if cyc else None
        row["cycle_times_s"] = cyc
        out[t] = row
    return out


def team_table(fuel: FuelStats, ratings: RatingResult, epa: dict[int, TeamEpa], tba_copr: dict[str, dict[int, float]],
               rankings: dict[int, dict[str, str]], video: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for t in ratings.teams:
        s = fuel.team_summary(t)
        v = video.get(t, {})
        e = epa.get(t)
        rk = rankings.get(t, {})
        rows.append({
            "team": t,
            "rank [official]": int(rk["Rank"]) if rk.get("Rank") else None,
            "record [official]": rk.get("Record (W-L-T)"),
            "OPR": ratings.opr[t],
            "fuel/match [est]": s.get("est_fuel_per_match"),
            "fuel COPR": s.get("fuel_copr"),
            "fuel COPR (TBA)": tba_copr.get("Hub Total Fuel Count", {}).get(t),
            "auto fuel": s.get("auto_fuel_copr"),
            "teleop fuel": s.get("teleop_fuel_copr"),
            "endgame fuel": s.get("endgame_fuel_copr"),
            "scored BPS [est]": s.get("est_scored_bps"),
            "EPA": e.total if e and e.total is not None else None,
            "avg speed [video]": v.get("avg_speed"),
            "top speed p90 [video]": v.get("p90_speed"),
            "max speed [video]": v.get("max_speed"),
            "moving % [video]": v.get("moving_pct"),
            "shots/match [video]": v.get("shots"),
            "shooting BPS [video]": v.get("bps_burst"),
            "median cycle s [video]": v.get("cycle_median_s"),
            "best cycle s [video]": v.get("cycle_best_s"),
            "video matches": v.get("video_matches", 0),
            "speed unit": v.get("unit", ""),
        })
    rows.sort(key=lambda r: -(r["fuel/match [est]"] or 0))
    return rows


def match_tables(team: int, matches: list[Match], fuel: FuelStats, ratings: RatingResult,
                 video_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vids = {r["match"]: r for r in video_results}
    out = []
    for m in matches:
        if m.comp_level != "qm" or m.alliance_of(team) is None or m.key not in fuel.per_match:
            continue
        vrob = {str(rb["team"]): rb for rb in vids.get(m.key, {}).get("robots", []) if rb.get("team")}
        rows = []
        for e in fuel.per_match[m.key]:
            v = vrob.get(str(e.team), {})
            rows.append({
                "team": e.team, "alliance": e.color, "OPR": ratings.opr.get(e.team),
                "alliance fuel [official]": e.alliance_fuel["total"],
                "auto/teleop/endgame alliance fuel [official]": f'{e.alliance_fuel["auto"]:.0f}/{e.alliance_fuel["teleop"]:.0f}/{e.alliance_fuel["endgame"]:.0f}',
                "fuel scored [est]": e.est_fuel["total"],
                "climb [official]": e.climb,
                "avg speed [video]": v.get("avg_speed"), "max speed [video]": v.get("max_speed"),
                "shots [video]": v.get("shots"), "shooting BPS [video]": v.get("bps_burst"),
                "median cycle s [video]": v.get("cycle_median_s"),
            })
        out.append({"match": m.key, "short": m.short, "color": m.alliance_of(team),
                    "score": f"{m.score(m.alliance_of(team))}-{m.score('blue' if m.alliance_of(team) == 'red' else 'red')}",
                    "rows": rows})
    return out


def _fmt(v: Any) -> str:
    if v is None or v == "":
        return "–"
    if isinstance(v, float):
        return f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"
    return str(v)


def md_table(rows: list[dict[str, Any]], highlight: int | None = None) -> str:
    if not rows:
        return "_no data_\n"
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        cells = [_fmt(r[c]) for c in cols]
        if highlight is not None and r.get("team") == highlight:
            cells = [f"**{c}**" for c in cells]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def write_csv(rows: list[dict[str, Any]], path: Path) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})


# ------------------------------------------------------------------------- charts
def _bar_chart(rows: list[dict[str, Any]], key: str, team: int, title: str, xlabel: str, path: Path,
               note: str = "", lower_is_better: bool = False) -> bool:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = [(r["team"], r[key]) for r in rows if r.get(key) is not None]
    if len(data) < 2:
        return False
    data.sort(key=lambda x: x[1], reverse=not lower_is_better)
    n = len(data)
    fig, ax = plt.subplots(figsize=(7.2, max(2.6, 0.24 * n + 1.2)), dpi=150)
    ys = list(range(n))[::-1]
    colors = [ACCENT if t == team else MUTED for t, _ in data]
    ax.barh(ys, [v for _, v in data], color=colors, height=0.72, edgecolor="white", linewidth=1)
    ax.set_yticks(ys, [str(t) for t, _ in data], fontsize=7, color=INK2)
    for y, (t, v) in zip(ys, data):
        if t == team:
            ax.text(v, y, f"  {v:.2f}" if abs(v) < 10 else f"  {v:.1f}", va="center", fontsize=8, color=INK, fontweight="bold")
            ax.get_yticklabels()[ys.index(y)].set_color(INK)
            ax.get_yticklabels()[ys.index(y)].set_fontweight("bold")
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.set_xlabel(xlabel, fontsize=8, color=INK2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(axis="x", colors=INK2, labelsize=7)
    ax.tick_params(axis="y", length=0)
    ax.xaxis.grid(True, color="#ececec", linewidth=0.6)
    ax.set_axisbelow(True)
    if note:
        fig.text(0.01, 0.005, note, fontsize=6.5, color=INK2, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03 if note else 0, 1, 1))
    fig.savefig(path)
    plt.close(fig)
    return True


def _per_match_chart(mt: list[dict[str, Any]], team: int, path: Path) -> bool:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if not mt:
        return False
    labels = [m["short"] for m in mt]
    tot = [next(r for r in m["rows"] if r["team"] == team)["alliance fuel [official]"] for m in mt]
    own = [next(r for r in m["rows"] if r["team"] == team)["fuel scored [est]"] for m in mt]
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=150)
    xs = range(len(labels))
    ax.bar(xs, tot, color=MUTED, width=0.62, label="Alliance FUEL scored (official)")
    ax.bar(xs, own, color=ACCENT, width=0.62, label=f"{team} share (estimated)", edgecolor="white", linewidth=1)
    for x, v in zip(xs, own):
        ax.text(x, v, f"{v:.0f}", ha="center", va="bottom", fontsize=7, color=INK)
    ax.set_xticks(list(xs), labels, fontsize=7.5, color=INK2)
    ax.set_title(f"FUEL scored per match: {team}'s alliances", loc="left", fontsize=10, color=INK)
    ax.set_ylabel("balls (FUEL)", fontsize=8, color=INK2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#ececec", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", colors=INK2, labelsize=7)
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    fig.text(0.01, 0.005, "Team share = alliance FUEL split by FUEL component OPR (estimate).", fontsize=6.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path)
    plt.close(fig)
    return True


def _cycle_chart(video: dict[int, dict[str, Any]], team: int, path: Path) -> bool:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = [(t, v["cycle_times_s"]) for t, v in video.items() if v.get("cycle_times_s")]
    if len(data) < 1:
        return False
    data.sort(key=lambda x: median(x[1]))
    fig, ax = plt.subplots(figsize=(7.2, max(2.4, 0.3 * len(data) + 1.2)), dpi=150)
    for y, (t, cyc) in enumerate(reversed(data)):
        c = ACCENT if t == team else "#9a9a9a"
        ax.scatter(cyc, [y] * len(cyc), s=18, color=c, alpha=0.8, edgecolors="white", linewidths=0.8, zorder=3)
        ax.plot([median(cyc)] * 2, [y - 0.3, y + 0.3], color=INK, linewidth=2, zorder=4)
    ax.set_yticks(range(len(data)), [str(t) for t, _ in reversed(data)], fontsize=7, color=INK2)
    ax.set_title("Teleop cycle times (each dot = one cycle, bar = median)", loc="left", fontsize=10, color=INK)
    ax.set_xlabel("seconds between shooting bursts (lower = faster)", fontsize=8, color=INK2)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.xaxis.grid(True, color="#ececec", linewidth=0.6)
    ax.tick_params(axis="y", length=0)
    fig.text(0.01, 0.005, "Video estimate from analysed footage only.", fontsize=6.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path)
    plt.close(fig)
    return True


def make_charts(rows: list[dict[str, Any]], mt: list[dict[str, Any]], video: dict[int, dict[str, Any]], team: int,
                out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    made = []
    unit = next((r["speed unit"] for r in rows if r.get("speed unit")), "px")
    specs = [
        ("fuel/match [est]", "FUEL scored per match by team (estimated)", "balls per match",
         "Alliance FUEL from official breakdowns, split by FUEL component OPR.", "fuel_per_match.png", False),
        ("scored BPS [est]", "Scoring rate over active-HUB time (estimated)", "balls per second of active HUB time",
         "FUEL per match / 110 s of active HUB time; match average, not shooter speed.", "scored_bps.png", False),
        ("OPR", "OPR by team (qualifications)", "points", "", "opr.png", False),
        ("avg speed [video]", "Average driving speed while moving", f"{unit}/s", "Video estimate.", "speed_avg.png", False),
        ("top speed p90 [video]", "Top speed (90th percentile)", f"{unit}/s", "Video estimate.", "speed_p90.png", False),
        ("shooting BPS [video]", "Shooting rate inside a volley (BPS)", "balls per second while shooting",
         "Video estimate: balls / seconds spent in shooting bursts.", "shooting_bps.png", False),
        ("shots/match [video]", "Balls shot per match", "balls per match", "Video estimate (shots, not makes).",
         "shots_per_match.png", False),
        ("median cycle s [video]", "Median cycle time", "seconds (lower = faster)", "Video estimate.",
         "cycle_median.png", True),
    ]
    for key, title, xl, note, fn, low in specs:
        if _bar_chart(rows, key, team, title, xl, out / fn, note, low):
            made.append(fn)
    if _per_match_chart(mt, team, out / "per_match_fuel.png"):
        made.append("per_match_fuel.png")
    if _cycle_chart(video, team, out / "cycle_times.png"):
        made.append("cycle_times.png")
    return made


def video_feedback_metrics(team: int, video_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Flatten video metrics for the feedback rules: the team's mean over its matches + peer medians."""
    own: dict[str, list] = {}
    peers: dict[str, list] = {}
    for r in video_results:
        for rob in r["robots"]:
            tgt = own if rob.get("team") == team else peers
            for k in ["distance", "avg_speed", "p90_speed", "max_speed", "idle_pct", "moving_pct", "auto_distance",
                      "auto_time_to_move_s", "zone_cycles", "defense_received_s", "defense_given_s",
                      "endgame_in_target_pct", "coverage_pct", "shots", "bps_burst", "cycle_median_s", "bursts"]:
                if rob.get(k) is not None:
                    tgt.setdefault(k, []).append(rob[k])
    out: dict[str, Any] = {}
    if not own:
        return out
    rename = {"coverage_pct": "track_coverage_pct", "zone_cycles": "cycles"}
    for k, vals in own.items():
        out[f"video.{rename.get(k, k)}"] = mean(vals)
    for k, vals in peers.items():
        out[f"video.peer.{rename.get(k, k)}_median"] = median(vals)
    unit = next((rb.get("unit") for r in video_results for rb in r["robots"]), "px")
    out["video.speed_unit"] = f"{unit}/s"
    out["video.dist_unit"] = unit
    out["video.matches"] = len({r["match"] for r in video_results})
    return out
