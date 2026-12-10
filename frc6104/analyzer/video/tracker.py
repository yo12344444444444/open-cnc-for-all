"""Fast multi-object tracker: constant-velocity Kalman per track + IoU/distance matching,
colour-gated (a red robot never matches a blue detection). Broken tracks are later
stitched into identity "chains" by colour, time gap and plausible speed."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .detect import Detections


def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)), np.float32)
    x0 = np.maximum(a[:, None, 0], b[None, :, 0])
    y0 = np.maximum(a[:, None, 1], b[None, :, 1])
    x1 = np.minimum(a[:, None, 2], b[None, :, 2])
    y1 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(aa[:, None] + ab[None, :] - inter, 1e-6)


class Kalman:
    """State [cx, cy, w, h, vx, vy]; measurement [cx, cy, w, h]."""

    def __init__(self, box: np.ndarray, dt: float):
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        w, h = box[2] - box[0], box[3] - box[1]
        self.x = np.array([cx, cy, w, h, 0.0, 0.0])
        self.P = np.diag([10.0, 10.0, 10.0, 10.0, 100.0, 100.0])
        self.F = np.eye(6)
        self.F[0, 4] = self.F[1, 5] = dt
        self.H = np.eye(4, 6)
        q = max(w, h, 1.0)
        self.Q = np.diag([0.05 * q, 0.05 * q, 0.02 * q, 0.02 * q, 0.5 * q, 0.5 * q]) ** 2 * 0.05
        self.R = np.diag([0.05 * q, 0.05 * q, 0.1 * q, 0.1 * q]) ** 2

    def predict(self) -> np.ndarray:
        self.x = self.F @ self.x
        self.x[2:4] = np.maximum(self.x[2:4], 1.0)
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self.box()

    def update(self, box: np.ndarray) -> None:
        z = np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, box[2] - box[0], box[3] - box[1]])
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(6) - K @ self.H) @ self.P

    def box(self) -> np.ndarray:
        cx, cy, w, h = self.x[:4]
        return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], np.float32)


@dataclass
class Track:
    tid: int
    color: int
    kf: Kalman
    times: list[float] = field(default_factory=list)
    boxes: list[np.ndarray] = field(default_factory=list)   # smoothed (posterior) boxes
    observed: list[bool] = field(default_factory=list)
    hits: int = 0
    misses: int = 0

    @property
    def start(self) -> float:
        return self.times[0]

    @property
    def end(self) -> float:
        return self.times[self.last_obs_index()]

    def last_obs_index(self) -> int:
        for i in range(len(self.observed) - 1, -1, -1):
            if self.observed[i]:
                return i
        return len(self.observed) - 1

    def trimmed(self) -> "Track":
        """Drop trailing predicted-only samples."""
        k = self.last_obs_index() + 1
        t = Track(self.tid, self.color, self.kf, self.times[:k], self.boxes[:k], self.observed[:k], self.hits, self.misses)
        return t

    def arrays(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        return np.asarray(self.times), np.asarray(self.boxes, np.float32), np.asarray(self.observed)


class Tracker:
    def __init__(self, cfg: dict[str, Any], frame_hw: tuple[int, int], fps: float):
        self.cfg = cfg
        self.dt = 1.0 / fps
        self.diag = float(np.hypot(*frame_hw))
        self.max_age = max(1, int(round(cfg["max_age_s"] * fps)))
        self.max_dist = cfg["max_center_dist_frac"] * self.diag
        self.iou_min = cfg["iou_match"]
        self.active: list[Track] = []
        self.done: list[Track] = []
        self._next = 1

    def update(self, t: float, det: Detections) -> list[Track]:
        preds = np.array([tr.kf.predict() for tr in self.active], np.float32).reshape(-1, 4)
        matched_t, matched_d = set(), set()
        if len(self.active) and len(det):
            iou = iou_matrix(preds, det.boxes)
            pc = (preds[:, :2] + preds[:, 2:]) / 2
            dc = (det.boxes[:, :2] + det.boxes[:, 2:]) / 2
            dist = np.linalg.norm(pc[:, None] - dc[None], axis=2)
            same = np.array([tr.color for tr in self.active])[:, None] == det.colors[None, :]
            # slow-down gate for tracks that have been missing (they may have moved further)
            ages = np.array([tr.misses for tr in self.active])[:, None]
            gate = same & ((iou >= self.iou_min) | (dist <= self.max_dist * (1 + 0.5 * ages)))
            cost = np.where(gate, (1 - iou) + dist / self.max_dist, np.inf)
            # greedy assignment on the cost matrix (<= ~10 objects -> optimal in practice)
            order = np.dstack(np.unravel_index(np.argsort(cost, axis=None), cost.shape))[0]
            for ti, di in order:
                if not np.isfinite(cost[ti, di]):
                    break
                if ti in matched_t or di in matched_d:
                    continue
                matched_t.add(int(ti))
                matched_d.add(int(di))
                tr = self.active[ti]
                tr.kf.update(det.boxes[di])
                tr.hits += 1
                tr.misses = 0
                tr.times.append(t)
                tr.boxes.append(tr.kf.box())
                tr.observed.append(True)
        survivors = []
        for i, tr in enumerate(self.active):
            if i not in matched_t:
                tr.misses += 1
                tr.times.append(t)
                tr.boxes.append(tr.kf.box())
                tr.observed.append(False)
            if tr.misses > self.max_age:
                self.done.append(tr.trimmed())
            else:
                survivors.append(tr)
        self.active = survivors
        for di in range(len(det)):
            if di in matched_d:
                continue
            tr = Track(self._next, int(det.colors[di]), Kalman(det.boxes[di], self.dt))
            self._next += 1
            tr.times.append(t)
            tr.boxes.append(det.boxes[di].copy())
            tr.observed.append(True)
            tr.hits = 1
            self.active.append(tr)
        return self.active

    def finalize(self) -> list[Track]:
        tracks = self.done + [tr.trimmed() for tr in self.active]
        self.active, self.done = [], []
        min_hits = int(self.cfg["min_hits"])
        out = []
        for tr in tracks:
            if tr.hits < min_hits:
                continue
            _, b, obs = tr.arrays()
            c = (b[obs, :2] + b[obs, 2:]) / 2
            if len(c) and np.ptp(c, axis=0).max() < self.cfg["static_max_disp_frac"] * self.diag and tr.hits > 5 * min_hits:
                continue  # never moves: broadcast overlay, alliance wall, bumper cart...
            out.append(tr)
        return sorted(out, key=lambda tr: tr.start)


@dataclass
class Chain:
    """An identity: one or more non-overlapping tracks of the same colour."""
    cid: int
    color: int
    tracks: list[Track]
    team: int | None = None
    ocr_votes: dict[int, int] = field(default_factory=dict)
    id_source: str = ""

    @property
    def start(self) -> float:
        return self.tracks[0].start

    @property
    def end(self) -> float:
        return self.tracks[-1].end

    def series(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        ts, bs, os_ = [], [], []
        for tr in self.tracks:
            t, b, o = tr.arrays()
            ts.append(t)
            bs.append(b)
            os_.append(o)
        return np.concatenate(ts), np.concatenate(bs), np.concatenate(os_)

    def box_at(self, t: float, tol: float) -> np.ndarray | None:
        for tr in self.tracks:
            if tr.start - tol <= t <= tr.end + tol:
                times, boxes, _ = tr.arrays()
                i = int(np.argmin(np.abs(times - t)))
                if abs(times[i] - t) <= tol:
                    return boxes[i]
        return None

    @property
    def n_observed(self) -> int:
        return sum(tr.hits for tr in self.tracks)


def link_tracks(tracks: list[Track], cfg: dict[str, Any], diag: float) -> list[Chain]:
    """Greedy stitching of track fragments into chains (same colour, small gap, plausible speed)."""
    max_gap = cfg["link_max_gap_s"]
    vmax = cfg["link_max_speed_frac"] * diag
    chains: list[Chain] = []
    for tr in sorted(tracks, key=lambda x: x.start):
        t0, b0, _ = tr.arrays()
        c0 = (b0[0, :2] + b0[0, 2:]) / 2
        best, best_cost = None, np.inf
        for ch in chains:
            if ch.color != tr.color:
                continue
            last = ch.tracks[-1]
            gap = tr.start - last.end
            if gap <= 0 or gap > max_gap:
                continue
            _, lb, lo = last.arrays()
            k = last.last_obs_index()
            c1 = (lb[k, :2] + lb[k, 2:]) / 2
            d = float(np.linalg.norm(c0 - c1))
            if d > vmax * max(gap, 0.2) + 0.05 * diag:
                continue
            cost = d / max(vmax, 1e-6) + gap
            if cost < best_cost:
                best, best_cost = ch, cost
        if best is None:
            chains.append(Chain(len(chains) + 1, tr.color, [tr]))
        else:
            best.tracks.append(tr)
    return chains
