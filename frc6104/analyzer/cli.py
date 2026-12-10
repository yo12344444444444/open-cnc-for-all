"""Command line: python -m analyzer {event,video,compilation,calibrate} ...  (run from frc6104/)"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from .config import DATA_DIR, OUTPUT_DIR, deep_merge, load_config, load_rules


def _cfg(args: argparse.Namespace) -> dict[str, Any]:
    cfg = load_config(getattr(args, "config", None))
    if getattr(args, "team", None):
        cfg["team"] = int(args.team)
    return cfg


# ------------------------------------------------------------------------- event
def cmd_event(args: argparse.Namespace) -> int:
    from .feedback.rules import evaluate, findings_json, findings_markdown
    from .stats.analysis import analyze_event
    from .stats.compare import (load_video_results, make_charts, match_tables, md_table, team_table,
                                video_by_team, video_feedback_metrics, write_csv)
    from .stats.event_report import key_findings, render_event_report
    from .stats.fuel import compute_fuel_stats
    from .stats.matches import load_matches
    from .stats.tba_matches import fetch_breakdowns

    cfg = _cfg(args)
    team, out = cfg["team"], Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    a = analyze_event(team, args.csv, args.html, cfg["event_key"], cfg["year"], use_statbotics=not args.no_statbotics)
    matches = load_matches(args.csv)
    bds = fetch_breakdowns([m.key for m in matches], refresh=args.refresh)
    fuel = compute_fuel_stats(matches, bds, active_seconds=cfg["game"]["hub_active_s"])
    vres = load_video_results(out)
    vteam = video_by_team(vres)
    rankings = {int(r["Team"]): r for r in (a.tba_page.rankings if a.tba_page else []) if r.get("Team", "").isdigit()}
    rows = team_table(fuel, a.ratings_qm, a.epa, a.tba_page.coprs if a.tba_page else {}, rankings, vteam)
    mt = match_tables(team, matches, fuel, a.ratings_qm, vres)

    metrics = a.stats_metrics()
    metrics.update({"team": team, "cfg.idle_min_s": cfg["metrics"]["idle_min_s"]})
    s = fuel.team_summary(team)
    n = len(rows)
    order = sorted(rows, key=lambda r: -(r["fuel/match [est]"] or 0))
    metrics.update({"fuel.per_match": s.get("est_fuel_per_match"), "fuel.rank": [r["team"] for r in order].index(team) + 1,
                    "fuel.n_teams": n, "fuel.scored_bps": s.get("est_scored_bps")})
    vm = video_feedback_metrics(team, vres)
    if vm.get("video.bps_burst") and vm.get("video.peer.bps_burst_median") and vm.get("video.cycle_median_s") \
            and vm.get("video.peer.cycle_median_s_median"):
        vm["video.collect_bottleneck"] = int(vm["video.bps_burst"] >= 0.9 * vm["video.peer.bps_burst_median"]
                                             and vm["video.cycle_median_s"] > 1.2 * vm["video.peer.cycle_median_s_median"])
    metrics.update(vm)
    findings = evaluate(load_rules(cfg), metrics)
    charts = make_charts(rows, mt, vteam, team, out / "charts")

    # ---- reports
    (out / "event_report.md").write_text(render_event_report(a, findings), encoding="utf-8")
    write_csv(rows, out / "team_comparison.csv")
    md = [f"# {team} vs every team at {cfg['event_key']}: speed, FUEL, BPS, cycles\n",
          "Source tags: **[official]** TBA breakdowns/rankings; **[est]** official alliance FUEL split by FUEL component OPR;",
          "**[video]** measured from match footage (blank = no footage analysed yet). `scored BPS` = FUEL scored per second of",
          "active HUB time (match average). `shooting BPS` = balls per second inside a volley (shooter speed).\n"]
    if s:
        md.append(f"**{team}:** {s['est_fuel_per_match']:.1f} FUEL scored per match (est), rank "
                  f"{metrics['fuel.rank']}/{n}; FUEL COPR {s['fuel_copr']:.1f} (auto {s['auto_fuel_copr']:.1f} / teleop "
                  f"{s['teleop_fuel_copr']:.1f} / endgame {s['endgame_fuel_copr']:.1f}); scored BPS {s['est_scored_bps']:.2f}; "
                  f"share of its alliances' FUEL {100 * s['avg_share_of_alliance_fuel']:.0f}%.\n")
    if vteam.get(team):
        v = vteam[team]
        md.append(f"**{team} video ({v['video_matches']} matches):** avg speed {v.get('avg_speed', 0):.2f} {v['unit']}/s, "
                  f"max {v.get('max_speed', 0):.2f}, shots/match {v.get('shots') or 0:.1f}, shooting BPS "
                  f"{v.get('bps_burst') or 0:.2f}, median cycle {v.get('cycle_median_s') or 0:.1f} s.\n")
    md.append("## All teams\n")
    md.append(md_table(rows, highlight=team))
    md.append(f"\n## {team}'s matches: all six robots\n")
    for m in mt:
        md.append(f"### {m['short']} ({m['color']}, {m['score']})\n")
        md.append(md_table(m["rows"], highlight=team))
    if charts:
        md.append("\n## Charts\n")
        md.extend(f"![{c}](charts/{c})\n" for c in charts)
    if findings:
        md.append("\n## Feedback\n")
        md.append(findings_markdown(findings))
    (out / "team_comparison.md").write_text("\n".join(md), encoding="utf-8")
    json.dump({"team": team, "fuel": s, "metrics": metrics, "findings": findings_json(findings),
               "per_match": mt, "teams": rows}, open(out / "summary.json", "w"), indent=1, default=str)

    print(f"Event analysis for {team} @ {cfg['event_key']} in {time.time() - t0:.1f}s "
          f"({fuel.n_with_breakdown} qual breakdowns, {len(vres)} analysed videos)")
    for line in key_findings(a):
        print(" -", line.replace("**", ""))
    print(f"Reports: {out / 'event_report.md'}, {out / 'team_comparison.md'}, charts in {out / 'charts'}")
    return 0


# ------------------------------------------------------------------------- video
def _find_match(key: str, csv_path: str):
    from .stats.matches import load_matches
    ms = load_matches(csv_path)
    key = key if "_" in key else None or key
    for m in ms:
        if m.key == key or m.short == key or m.key.endswith("_" + key):
            return m
    return None


def _run_one(job: dict[str, Any]) -> str:
    from .video.pipeline import analyze_video, save_result
    cfg = job["cfg"]
    m = _find_match(job["match"], job["csv"]) if job.get("match") else None
    res = analyze_video(job["video"], cfg, m, job.get("start", 0.0), job.get("duration"), job.get("homography"),
                        job.get("model"), job.get("seed"))
    p = save_result(res, Path(job["out"]))
    tgt = next((r for r in res.robots if r.get("team") == cfg["team"]), None)
    msg = f"{res.match}: {res.benchmark['frames']} frames in {res.benchmark['wall_s']}s " \
          f"(decode {res.benchmark['decode_fps']} fps, ball pass {res.benchmark['ball_pass_fps']} fps)"
    if tgt:
        msg += f" | {cfg['team']}: avg {tgt['avg_speed']:.2f} {tgt['unit']}/s, shots {tgt['shots']}, " \
               f"BPS {tgt['bps_burst'] or 0:.2f}, cycles {tgt['cycle_times_s']}"
    for w in res.warnings:
        msg += f"\n   ! {w}"
    return msg + f"\n   -> {p}"


def cmd_video(args: argparse.Namespace) -> int:
    cfg = _cfg(args)
    if args.match_start is not None:
        cfg["video"]["match_start_s"] = args.match_start
    seed = tuple(float(x) for x in args.seed.split(",")) if args.seed else None
    print(_run_one(dict(cfg=cfg, video=args.video, match=args.match, csv=args.csv, start=args.start,
                        duration=args.duration, homography=args.homography, model=args.model, seed=seed, out=args.out)))
    return 0


def cmd_compilation(args: argparse.Namespace) -> int:
    """Analyse every match of a compilation (segments JSON from make_compilation.py) in parallel."""
    cfg = _cfg(args)
    segs = json.load(open(args.segments))
    jobs = []
    for s in segs:
        start = float(s["compilation_start"]) + args.skip_title
        jobs.append(dict(cfg=cfg, video=args.video, match=s["match"], csv=args.csv, start=start,
                         duration=float(s["compilation_end"]) - start, homography=args.homography,
                         model=args.model, out=args.out))
    workers = args.jobs or max(1, min(len(jobs), (os.cpu_count() or 2) // 2))
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        for msg in ex.map(_run_one, jobs):
            print(msg)
    print(f"{len(jobs)} matches in {time.time() - t0:.1f}s on {workers} processes; building reports...")
    args.no_statbotics = getattr(args, "no_statbotics", False)
    return cmd_event(args)


def cmd_calibrate(args: argparse.Namespace) -> int:
    from .video.homography import calibrate
    cfg = _cfg(args)
    calibrate(args.video, args.t, args.out, cfg["field"]["length_m"], cfg["field"]["width_m"])
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m analyzer", description="FRC match analyzer (Team 6104 defaults)")
    ap.add_argument("--config", help="YAML/JSON merged over config/default.yaml")
    ap.add_argument("--team", type=int)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--csv", default=str(DATA_DIR / "2026isios_matches.csv"))
        p.add_argument("--html", default=str(DATA_DIR / "tba_2026isios_event.html"))
        p.add_argument("--out", default=str(OUTPUT_DIR))
        p.add_argument("--no-statbotics", action="store_true")
        p.add_argument("--refresh", action="store_true", help="ignore the on-disk HTTP cache")

    p = sub.add_parser("event", help="stats + comparison + charts + feedback (merges any analysed videos)")
    common(p)
    p.set_defaults(fn=cmd_event)

    p = sub.add_parser("video", help="analyse one match video")
    common(p)
    p.add_argument("video")
    p.add_argument("--match", help="match key or short name, e.g. qm5")
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float)
    p.add_argument("--match-start", help='seconds into the clip where AUTO starts, or "auto"')
    p.add_argument("--homography", help="JSON from `calibrate` (gives metres instead of pixels)")
    p.add_argument("--model", help="optional ONNX YOLO model for robots")
    p.add_argument("--seed", help="X,Y,T: pixel position of the team's robot (analysis frame) at clip time T")
    p.set_defaults(fn=cmd_video)

    p = sub.add_parser("compilation", help="analyse every match in a compilation MP4, then build reports")
    common(p)
    p.add_argument("video")
    p.add_argument("--segments", required=True, help="*.segments.json written by make_compilation.py")
    p.add_argument("--skip-title", type=float, default=0.0, help="seconds to skip at each clip start")
    p.add_argument("--homography")
    p.add_argument("--model")
    p.add_argument("--jobs", type=int)
    p.set_defaults(fn=cmd_compilation)

    p = sub.add_parser("calibrate", help="click field landmarks once per camera -> homography JSON")
    p.add_argument("video")
    p.add_argument("--t", type=float, default=30.0)
    p.add_argument("--out", default="homography.json")
    p.set_defaults(fn=cmd_calibrate)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
