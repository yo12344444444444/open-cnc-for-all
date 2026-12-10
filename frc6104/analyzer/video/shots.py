"""FUEL shot detection: balls per robot, BPS and cycle times.

Fast path (no model): each frame's game-piece colour mask (HSV) is ANDed with a motion
mask (|frame - previous frame|). That keeps balls IN FLIGHT and drops balls sitting on the
carpet or inside robots. Small round blobs become ball detections and are linked into
short tracks by nearest neighbour. A track is a SHOT when it starts next to a robot,
moves fast and gets clearly farther from that robot. Each shot is credited to that robot.

Shots of one robot closer than `burst_gap_s` form a burst (one volley).
  * BPS (burst)  = balls / seconds spent in bursts  -> shooter + feeder rate
  * BPS (match)  = balls / match seconds            -> overall throughput
  * cycle time   = start of one burst -> start of the next (collect + drive + shoot)

All numbers are video estimates. Balls hidden behind robots or the HUB, and balls that
leave the frame, are not counted. Compare robots inside the SAME footage, and use the
official alliance FUEL counts (stats/fuel.py) as ground truth for totals.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import cv2
import numpy as np


@dataclass
class BallTrack:
    t: list[float] = field(default_factory=list)
    p: list[np.ndarray] = field(default_factory=list)
    misses: int = 0

    @property
    def start(self) -> float:
        return self.t[0]

    @property
    def end(self) -> float:
        return self.t[-1]


@dataclass
class Shot:
    t: float
    robot: str
    xy: tuple[float, float]
    speed_px_s: float


class BallDetector:
    def __init__(self, cfg: dict[str, Any], frame_hw: tuple[int, int], roi_mask: np.ndarray):
        self.cfg = cfg
        h, w = frame_hw
        area = h * w
        self.min_area = max(2, cfg["min_area_frac"] * area)
        self.max_area = cfg["max_area_frac"] * area
        self.ranges = [(np.array(lo, np.uint8), np.array(hi, np.uint8)) for lo, hi in cfg["hsv_ranges"]]
        self.roi = roi_mask
        self.prev_gray: np.ndarray | None = None
        self.kernel = np.ones((3, 3), np.uint8)

    def detect_batch(self, frames: np.ndarray) -> list[np.ndarray]:
        """frames (N,H,W,3) BGR -> list of (K,2) centroids per frame."""
        n, h, w = frames.shape[:3]
        stacked = frames.reshape(n * h, w, 3)
        hsv = cv2.cvtColor(stacked, cv2.COLOR_BGR2HSV)
        color = np.zeros((n * h, w), np.uint8)
        for lo, hi in self.ranges:
            color |= cv2.inRange(hsv, lo, hi)
        gray = cv2.cvtColor(stacked, cv2.COLOR_BGR2GRAY).reshape(n, h, w)
        prev = np.concatenate([gray[:1] if self.prev_gray is None else self.prev_gray[None], gray[:-1]], 0)
        motion = (cv2.absdiff(gray.reshape(n * h, w), prev.reshape(n * h, w)) > self.cfg["motion_thresh"]).astype(np.uint8) * 255
        motion = cv2.dilate(motion, self.kernel)
        mask = cv2.bitwise_and(color, motion)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        self.prev_gray = gray[-1]
        num, _, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
        out: list[list[np.ndarray]] = [[] for _ in range(n)]
        for i in range(1, num):
            x, y, bw, bh, a = stats[i]
            if a < self.min_area or a > self.max_area:
                continue
            if max(bw, bh) > 2.5 * max(1, min(bw, bh)):  # balls are round-ish (allow motion blur)
                continue
            cx, cy = cents[i]
            fi = int(cy // h)
            cy -= fi * h
            if fi >= n or self.roi[int(min(cy, h - 1)), int(min(cx, w - 1))] == 0:
                continue
            out[fi].append(np.array([cx, cy], np.float32))
        return [np.array(o, np.float32).reshape(-1, 2) for o in out]


class BallTracker:
    def __init__(self, gate_px: float, max_miss: int = 1):
        self.gate = gate_px
        self.max_miss = max_miss
        self.active: list[BallTrack] = []
        self.done: list[BallTrack] = []

    def update(self, t: float, pts: np.ndarray) -> None:
        """Globally-greedy assignment: all (track, detection) pairs sorted by distance to the
        constant-velocity prediction; closest pairs are matched first (near-optimal, O(TD log TD))."""
        used = np.zeros(len(pts), bool)
        matched: set[int] = set()
        if self.active and len(pts):
            preds = []
            for tr in self.active:
                if len(tr.p) > 1:
                    v = (tr.p[-1] - tr.p[-2]) / max(tr.t[-1] - tr.t[-2], 1e-3)
                    preds.append(tr.p[-1] + v * (t - tr.t[-1]))
                else:
                    preds.append(tr.p[-1])
            d = np.hypot(*(np.asarray(preds)[:, None, :] - pts[None, :, :]).transpose(2, 0, 1))
            for flat in np.argsort(d, axis=None):
                i, j = divmod(int(flat), len(pts))
                if d[i, j] >= self.gate:
                    break
                if i in matched or used[j]:
                    continue
                tr = self.active[i]
                tr.t.append(t)
                tr.p.append(pts[j])
                tr.misses = 0
                matched.add(i)
                used[j] = True
        keep = []
        for i, tr in enumerate(self.active):
            if i not in matched:
                tr.misses += 1
            (keep if tr.misses <= self.max_miss else self.done).append(tr)
        self.active = keep
        for j in np.flatnonzero(~used):
            self.active.append(BallTrack([t], [pts[j]]))

    def finalize(self) -> list[BallTrack]:
        self.done.extend(self.active)
        self.active = []
        return self.done


RobotBoxes = Callable[[float], list[tuple[str, np.ndarray]]]


def _box_distance(pt: np.ndarray, box: np.ndarray, up: float) -> float:
    """Distance from a point to the robot's launch region: the bumper box extended upward
    by `up` x box width (shooters sit above the bumpers in a broadcast view)."""
    bw = box[2] - box[0]
    x0, x1, y0, y1 = box[0], box[2], box[1] - up * bw, box[3]
    dx = max(x0 - pt[0], 0.0, pt[0] - x1)
    dy = max(y0 - pt[1], 0.0, pt[1] - y1)
    return float(np.hypot(dx, dy))


def classify_shots(tracks: list[BallTrack], robots_at: RobotBoxes, cfg: dict[str, Any], diag: float) -> list[Shot]:
    shots: list[Shot] = []
    min_speed = cfg["min_speed_frac_s"] * diag
    gate = cfg["gate_frac"] * diag
    tracks = sorted((tr for tr in tracks if len(tr.t) >= 2), key=lambda tr: tr.start)
    ends = [(tr.end, np.asarray(tr.p[-1]), (np.asarray(tr.p[-1]) - np.asarray(tr.p[-2])) / max(tr.t[-1] - tr.t[-2], 1e-3))
            for tr in tracks]
    for idx, tr in enumerate(tracks):
        if len(tr.t) < cfg["min_track_len"]:
            continue
        p = np.asarray(tr.p)
        steps = np.hypot(*np.diff(p, axis=0).T) / np.maximum(np.diff(np.asarray(tr.t)), 1e-3)
        speed = float(np.median(steps))  # path speed: robust for arcs that rise and fall
        if speed < min_speed:
            continue
        v0 = (p[min(2, len(p) - 1)] - p[0]) / max(tr.t[min(2, len(p) - 1)] - tr.t[0], 1e-3)
        # Continuation of a ball already in flight (tracker lost it for a moment)? -> not a new shot.
        cont = False
        for j in range(idx):
            te, pe, ve = ends[j]
            gap = tr.start - te
            if not 0 < gap <= cfg["continuation_s"]:
                continue
            near = np.hypot(*(pe + ve * gap - p[0])) < cfg["continuation_gate"] * gate
            same_dir = float(np.dot(ve, v0)) > 0.7 * np.linalg.norm(ve) * np.linalg.norm(v0)
            if near and same_dir:
                cont = True
                break
        if cont:
            continue
        frame_dt = (tr.t[1] - tr.t[0]) if len(tr.t) > 1 else 0.07
        launch = p[0] - v0 * frame_dt          # back-project one frame toward the launcher
        best, best_d = None, np.inf
        for label, box in robots_at(tr.start):
            bw = max(box[2] - box[0], 1.0)
            d = min(_box_distance(launch, box, cfg["launch_up_box"]), _box_distance(p[0], box, cfg["launch_up_box"]))
            cx, cy = (box[0] + box[2]) / 2, box[1]
            away = float(np.dot(v0, p[0] - np.array([cx, cy])))   # must move away from the robot
            if d <= cfg["launch_radius_box"] * bw and away > 0 and d < best_d:
                best, best_d = label, d
        if best is not None:
            shots.append(Shot(tr.start, best, (float(p[0, 0]), float(p[0, 1])), speed))
    shots.sort(key=lambda s: s.t)
    return shots


def shot_summary(times: list[float], match_start: float, match_len: float, auto_s: float, cfg: dict[str, Any],
                 fps: float) -> dict[str, Any]:
    ts = sorted(t for t in times if match_start <= t <= match_start + match_len)
    out: dict[str, Any] = {"shots": len(ts), "auto_shots": sum(t < match_start + auto_s for t in ts)}
    out["teleop_shots"] = out["shots"] - out["auto_shots"]
    bursts: list[list[float]] = []
    for t in ts:
        if bursts and t - bursts[-1][-1] <= cfg["burst_gap_s"]:
            bursts[-1].append(t)
        else:
            bursts.append([t])
    out["bursts"] = len(bursts)
    multi = [b for b in bursts if len(b) >= 2]   # a lone ball has no meaningful rate
    shoot_time = sum(b[-1] - b[0] + 1.0 / fps for b in multi)
    out["bps_burst"] = sum(len(b) for b in multi) / shoot_time if shoot_time > 0 else None
    out["bps_match"] = len(ts) / match_len if match_len > 0 else None
    starts = [b[0] for b in bursts]
    cyc = [b - a for a, b in zip(starts, starts[1:]) if cfg["min_cycle_s"] <= b - a <= cfg["max_cycle_s"]]
    out["cycle_times_s"] = [round(c, 2) for c in cyc]
    out["cycle_median_s"] = float(np.median(cyc)) if cyc else None
    out["cycle_mean_s"] = float(np.mean(cyc)) if cyc else None
    out["cycle_best_s"] = float(min(cyc)) if cyc else None
    out["burst_sizes"] = [len(b) for b in bursts]
    return out
