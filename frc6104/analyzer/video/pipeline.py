"""Analyse one match video: track all robots, find the target team, measure speed/shots/cycles.

One ffmpeg decode per match at the ball-pass rate (e.g. 15 fps, downscaled in ffmpeg).
Robot detection + tracking runs on every k-th of those frames (robot pass, e.g. 5 fps);
the ball/shot pass uses every frame. Matches are processed in parallel processes by cli.py.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..stats.matches import Match
from .decode import grab_frames, iter_batches, probe
from .detect import COLOR_NAMES, ColorDetector, OnnxDetector, build_roi_mask
from .homography import Homography
from .metrics import RobotMetrics, add_contact_metrics, add_zone_metrics, chain_positions, kinematics, robot_metrics
from .ocr import BumperOcr, bumper_crop, vote
from .shots import BallDetector, BallTracker, classify_shots, shot_summary
from .tracker import Chain, Tracker, link_tracks


@dataclass
class MatchVideoResult:
    match: str
    team: int
    video: str
    start: float
    duration: float
    match_start: float
    match_len: float
    unit: str
    robots: list[dict[str, Any]]
    target_label: str | None
    identification: dict[str, Any]
    benchmark: dict[str, float]
    warnings: list[str] = field(default_factory=list)
    shots: list[dict[str, Any]] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _identify(chains: list[Chain], video: str, match: Match | None, cfg: dict[str, Any], scale: float,
              seed: tuple[float, float, float] | None, start: float) -> dict[str, Any]:
    """Assign team numbers to chains: OCR votes, then Hungarian-free greedy per colour."""
    info: dict[str, Any] = {"method": "none", "votes": {}}
    if match is None:
        return info
    ocfg = cfg["ocr"]
    if seed is not None:  # user clicked the robot: nearest chain at that time gets the team
        sx, sy, st = seed
        best, bd = None, np.inf
        for ch in chains:
            b = ch.box_at(st, 0.5)
            if b is not None:
                d = float(np.hypot((b[0] + b[2]) / 2 - sx, (b[1] + b[3]) / 2 - sy))
                if d < bd:
                    best, bd = ch, d
        if best is not None:
            best.team, best.id_source = cfg["team"], "seed"
            info["method"] = "seed"
    ocr = BumperOcr(ocfg["engine"], ocfg["upscale"]) if ocfg["engine"] != "none" else None
    if ocr is not None and ocr.available:
        long_chains = sorted(chains, key=lambda c: -c.n_observed)[:12]
        if long_chains:
            t0 = min(c.start for c in long_chains)
            t1 = max(c.end for c in long_chains)
            times = list(np.linspace(t0, t1, ocfg["samples"] + 2)[1:-1])
            frames = grab_frames(video, [start + t for t in times], None)
            for t in times:
                fr = frames.get(start + t)
                if fr is None:
                    continue
                for ch in long_chains:
                    b = ch.box_at(t, 0.3)
                    if b is None:
                        continue
                    cands = list(match.teams(COLOR_NAMES[ch.color]))
                    for team, n in vote(ocr.read(bumper_crop(fr, b, scale)), cands).items():
                        ch.ocr_votes[team] = ch.ocr_votes.get(team, 0) + n
        info["method"] = info["method"] if info["method"] == "seed" else f"ocr:{ocr.engine}"
    # greedy assignment by votes (each team once, each chain once)
    pairs = sorted(((n, ch.cid, team) for ch in chains for team, n in ch.ocr_votes.items()
                    if n >= ocfg["min_votes"]), reverse=True)
    taken_t = {ch.team for ch in chains if ch.team}
    taken_c = {ch.cid for ch in chains if ch.team}
    for n, cid, team in pairs:
        if cid in taken_c or team in taken_t:
            continue
        ch = next(c for c in chains if c.cid == cid)
        ch.team, ch.id_source = team, "ocr"
        taken_c.add(cid)
        taken_t.add(team)
    # Fragments of an identified robot: same colour, no time overlap, starts near its end.
    info["votes"] = {f"chain{ch.cid}": ch.ocr_votes for ch in chains if ch.ocr_votes}
    return info


def _detect_match_start(ks: list, thr: float, cfg: dict[str, Any]) -> float:
    """AUTO starts when >=3 robots begin moving within ~1 s after a still period."""
    if not ks:
        return 0.0
    t_all = np.arange(min(k.t[0] for k in ks if len(k.t)), max(k.t[-1] for k in ks if len(k.t)), 0.2)
    moving = np.zeros(len(t_all))
    for k in ks:
        if len(k.t) < 2:
            continue
        sp = np.interp(t_all, k.t, k.speed, left=0, right=0)
        moving += sp > thr
    still = 0.0
    for i, t in enumerate(t_all):
        if moving[i] >= 3 and still >= 3.0:
            return float(max(t - 0.4, 0.0))
        still = still + 0.2 if moving[i] <= 1 else 0.0
    return 0.0


def analyze_video(video: str | Path, cfg: dict[str, Any], match: Match | None = None, start: float = 0.0,
                  duration: float | None = None, homography_path: str | None = None,
                  model_path: str | None = None, seed: tuple[float, float, float] | None = None) -> MatchVideoResult:
    video = str(video)
    vcfg, scfg = cfg["video"], cfg["shots"]
    info = probe(video)
    w, h = info.analysis_size(vcfg["analysis_width"])
    scale = info.width / w
    diag = float(np.hypot(w, h))
    hom = Homography.load(homography_path).scaled_to(w, h) if homography_path else None
    poly = hom.field_polygon(cfg["field"]["length_m"], cfg["field"]["width_m"]) if hom else None
    roi = build_roi_mask(h, w, vcfg["roi"], vcfg["exclude_regions"], poly)
    det = OnnxDetector(model_path, cfg["detect"], roi) if model_path else ColorDetector(cfg["detect"], (h, w), roi)
    ball_fps = float(scfg["fps"]) if scfg["enabled"] else float(vcfg["sample_fps"])
    every = max(1, int(round(ball_fps / vcfg["sample_fps"])))
    robot_fps = ball_fps / every
    tracker = Tracker(cfg["track"], (h, w), robot_fps)
    balls = BallDetector(scfg, (h, w), roi) if scfg["enabled"] else None
    btrack = BallTracker(scfg["gate_frac"] * diag, scfg["max_miss"])

    t0 = time.time()
    n_frames = 0
    t_robot = t_ball = 0.0
    for times, frames in iter_batches(video, ball_fps, vcfg["analysis_width"], start, duration,
                                      vcfg["batch_frames"], vcfg["hwaccel"], vcfg["ffmpeg_threads"], info):
        n_frames += len(frames)
        rel = times - start
        sel = np.flatnonzero(np.round(rel * ball_fps).astype(int) % every == 0)
        ta = time.time()
        if len(sel):
            for i, d in zip(sel, det.detect_batch(frames[sel])):
                tracker.update(float(rel[i]), d)
        tb = time.time()
        if balls is not None:
            for i, pts in enumerate(balls.detect_batch(frames)):
                btrack.update(float(rel[i]), pts)
        t_robot += tb - ta
        t_ball += time.time() - tb
    wall = time.time() - t0
    chains = link_tracks(tracker.finalize(), cfg["track"], diag)
    chains = [c for c in chains if c.n_observed >= cfg["track"]["min_hits"]]

    ident = _identify(chains, video, match, cfg, scale, seed, start)
    target = cfg["team"]
    unit = "m" if hom else "px"
    mcfg = cfg["metrics"]
    vmax = mcfg["max_speed_mps"] if hom else mcfg["max_speed_px_s"]
    ks, labels = [], []
    for ch in chains:
        t, xy, obs = chain_positions(ch.series(), hom)
        ks.append(kinematics(t, xy, obs, robot_fps, unit, vmax, mcfg["smooth_s"]))
        labels.append(str(ch.team) if ch.team else f"{COLOR_NAMES[ch.color]}-{ch.cid}")
    thr = mcfg["idle_speed_mps"] if hom else mcfg["idle_speed_px_s"]
    g = cfg["game"]
    match_len = g["auto_s"] + g["auto_teleop_gap_s"] + g["teleop_s"]
    ms_cfg = vcfg["match_start_s"]
    match_start = _detect_match_start(ks, thr, cfg) if ms_cfg == "auto" else float(ms_cfg)

    robots: list[RobotMetrics] = []
    for ch, k, lab in zip(chains, ks, labels):
        rm = robot_metrics(lab, ch.team, COLOR_NAMES[ch.color], k, cfg, match_start, match_len, hom is not None)
        if hom is not None:
            add_zone_metrics(rm, k, cfg, match_start, match_len)
        robots.append(rm)
    robot_px = float(np.median([np.median(c.series()[1][:, 2] - c.series()[1][:, 0]) for c in chains])) if chains else 20.0
    add_contact_metrics(robots, ks, cfg, hom is not None, robot_px, match_start, match_len)

    shot_list: list[dict[str, Any]] = []
    if balls is not None:
        series = {lab: ch.series() for ch, lab in zip(chains, labels)}

        def robots_at(t: float) -> list[tuple[str, np.ndarray]]:
            out = []
            for lab, (ts, bs, ob) in series.items():
                i = int(np.searchsorted(ts, t))
                for j in (i - 1, i):
                    if 0 <= j < len(ts) and abs(ts[j] - t) <= 1.5 / robot_fps:
                        out.append((lab, bs[j]))
                        break
            return out

        shots = classify_shots(btrack.finalize(), robots_at, scfg, diag)
        shot_list = [dict(t=round(s.t, 2), robot=s.robot, x=round(s.xy[0], 1), y=round(s.xy[1], 1)) for s in shots]
        for rm in robots:
            summ = shot_summary([s.t for s in shots if s.robot == rm.label], match_start, match_len, g["auto_s"], scfg, ball_fps)
            for k_, v in summ.items():
                if hasattr(rm, k_):
                    setattr(rm, k_, v)
    bench = {"frames": n_frames, "decode_fps": round(n_frames / max(wall, 1e-6), 1),
             "robot_pass_fps": round(n_frames / every / max(t_robot, 1e-6), 1),
             "ball_pass_fps": round(n_frames / max(t_ball, 1e-6), 1) if balls else 0.0, "wall_s": round(wall, 2)}
    warnings = []
    if not any(r.team == target for r in robots):
        warnings.append(f"Team {target} was not identified (OCR found no bumper number). Pass --seed X,Y,T "
                        "(pixel position in the analysis frame and clip time) or check the per-chain OCR votes.")
    if hom is None:
        warnings.append("No homography: speeds/distances are in image pixels (perspective distorts them). "
                        "Compare robots only within the same footage; run `calibrate` for metres.")
    return MatchVideoResult(
        match=match.key if match else Path(video).stem, team=target, video=video, start=start,
        duration=duration or info.duration, match_start=round(match_start, 2), match_len=match_len, unit=unit,
        robots=[r.as_dict() for r in robots], target_label=str(target) if any(r.team == target for r in robots) else None,
        identification=ident, benchmark=bench, warnings=warnings, shots=shot_list)


def save_result(res: MatchVideoResult, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"video_{res.match}.json"
    p.write_text(json.dumps(res.to_json(), indent=1, default=float), encoding="utf-8")
    return p
