"""Per-robot kinematics from tracks: speed, distance, idle time, zones, contact, cycles.

Position = bottom-centre of the robot box (where the bumpers touch the carpet), mapped
to field metres through the homography when one is given, otherwise kept in pixels
(units are reported with every number). Tracks are resampled onto a uniform time grid,
glitches (ID-switch jumps faster than `max_speed`) are cut, and positions are smoothed
with a Savitzky-Golay filter before differentiating, so peak speeds are not inflated by noise.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .homography import Homography


def savgol(y: np.ndarray, window: int, order: int = 2) -> np.ndarray:
    """Savitzky-Golay smoothing (numpy only). window is forced odd and <= len(y)."""
    n = len(y)
    if n < 5:
        return y.copy()
    window = min(window | 1, n if n % 2 else n - 1)
    if window <= order + 1:
        return y.copy()
    half = window // 2
    x = np.arange(-half, half + 1)
    a = np.vander(x, order + 1, increasing=True)
    coeffs = np.linalg.pinv(a)[0]
    pad = np.concatenate([np.full(half, y[0]), y, np.full(half, y[-1])])
    return np.convolve(pad, coeffs[::-1], mode="valid")


@dataclass
class Kinematics:
    t: np.ndarray          # uniform time grid (s, clip time)
    xy: np.ndarray         # (N, 2) smoothed position (m or px)
    speed: np.ndarray      # (N,) speed (m/s or px/s)
    valid: np.ndarray      # (N,) bool: inside an observed span (not a long gap)
    unit: str              # "m" or "px"


def chain_positions(series: tuple[np.ndarray, np.ndarray, np.ndarray], h: Homography | None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    t, boxes, obs = series
    foot = np.stack([(boxes[:, 0] + boxes[:, 2]) / 2, boxes[:, 3]], axis=1)
    xy = h.img_to_field(foot) if h is not None else foot
    return t, xy, obs


def kinematics(t: np.ndarray, xy: np.ndarray, obs: np.ndarray, fps: float, unit: str,
               max_speed: float, smooth_s: float = 0.6, max_gap_s: float = 1.0) -> Kinematics:
    order = np.argsort(t)
    t, xy, obs = t[order], xy[order], obs[order]
    t_obs, xy_obs = t[obs], xy[obs]
    if len(t_obs) < 2:
        return Kinematics(t_obs, xy_obs, np.zeros(len(t_obs)), np.ones(len(t_obs), bool), unit)
    # Cut physically impossible jumps (tracker ID switches) before smoothing.
    keep = np.ones(len(t_obs), bool)
    for i in range(1, len(t_obs)):
        j = np.flatnonzero(keep[:i])[-1]
        dt = max(t_obs[i] - t_obs[j], 1e-3)
        if np.linalg.norm(xy_obs[i] - xy_obs[j]) / dt > max_speed * 1.5:
            keep[i] = False
    t_obs, xy_obs = t_obs[keep], xy_obs[keep]
    grid = np.arange(t_obs[0], t_obs[-1] + 1e-9, 1.0 / fps)
    gx = np.interp(grid, t_obs, xy_obs[:, 0])
    gy = np.interp(grid, t_obs, xy_obs[:, 1])
    # A grid point is valid if an observation is within max_gap_s of it.
    nearest = np.abs(grid[:, None] - t_obs[None, :]).min(axis=1) if len(grid) * len(t_obs) < 4e6 else \
        np.abs(grid - t_obs[np.clip(np.searchsorted(t_obs, grid), 0, len(t_obs) - 1)])
    valid = nearest <= max_gap_s
    win = max(5, int(round(smooth_s * fps)))
    sx, sy = savgol(gx, win), savgol(gy, win)
    vx, vy = np.gradient(sx, grid), np.gradient(sy, grid)
    speed = np.minimum(np.hypot(vx, vy), max_speed)
    speed[~valid] = 0.0
    return Kinematics(grid, np.stack([sx, sy], 1), speed, valid, unit)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index runs where mask is True."""
    if not len(mask):
        return []
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def zone_of(xy: np.ndarray, zones: dict[str, list[float]]) -> np.ndarray:
    out = np.full(len(xy), "", dtype=object)
    for name, (x0, y0, x1, y1) in zones.items():
        inside = (xy[:, 0] >= x0) & (xy[:, 0] <= x1) & (xy[:, 1] >= y0) & (xy[:, 1] <= y1)
        out[inside & (out == "")] = name
    return out


def alliance_zones(cfg_field: dict[str, Any], color: str) -> dict[str, list[float]]:
    """Zones are written for BLUE; transform them for RED using the field symmetry."""
    zones = cfg_field["zones"]
    if color == "blue":
        return dict(zones)
    L, W = cfg_field["length_m"], cfg_field["width_m"]
    out = {}
    for k, (x0, y0, x1, y1) in zones.items():
        if cfg_field.get("symmetry", "rotational") == "rotational":
            out[k] = [L - x1, W - y1, L - x0, W - y0]
        else:
            out[k] = [L - x1, y0, L - x0, y1]
    return out


@dataclass
class RobotMetrics:
    label: str
    team: int | None
    color: str
    unit: str
    coverage_pct: float
    distance: float
    avg_speed: float           # mean speed while moving
    p90_speed: float
    max_speed: float
    moving_pct: float
    idle_pct: float
    idle_periods: list[tuple[float, float]] = field(default_factory=list)
    auto_distance: float = 0.0
    auto_time_to_move_s: float | None = None
    zone_time_s: dict[str, float] = field(default_factory=dict)
    endgame_in_target_pct: float | None = None
    zone_cycles: int | None = None
    contact_s: float = 0.0
    defense_given_s: float = 0.0
    defense_received_s: float = 0.0
    # filled by the shot analysis
    shots: int | None = None
    auto_shots: int | None = None
    teleop_shots: int | None = None
    bursts: int | None = None
    bps_burst: float | None = None     # balls / seconds actually shooting
    bps_match: float | None = None     # balls / match seconds
    cycle_median_s: float | None = None
    cycle_mean_s: float | None = None
    cycle_best_s: float | None = None
    cycle_times_s: list[float] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d["idle_periods"] = [[round(a, 2), round(b, 2)] for a, b in self.idle_periods]
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}


def robot_metrics(label: str, team: int | None, color: str, k: Kinematics, cfg: dict[str, Any],
                  match_start: float, match_len: float, homography: bool) -> RobotMetrics:
    mcfg, gcfg = cfg["metrics"], cfg["game"]
    idle_thr = mcfg["idle_speed_mps"] if homography else mcfg["idle_speed_px_s"]
    dt = np.diff(k.t, prepend=k.t[0]) if len(k.t) else np.zeros(0)
    in_match = (k.t >= match_start) & (k.t <= match_start + match_len)
    valid = k.valid & in_match
    n_valid = max(int(valid.sum()), 1)
    sp = k.speed[valid]
    moving = sp > idle_thr
    step = np.hypot(*np.diff(k.xy, axis=0).T) if len(k.xy) > 1 else np.zeros(0)
    vstep = valid[1:] & valid[:-1] if len(valid) > 1 else np.zeros(0, bool)
    distance = float(step[vstep].sum())
    idle_mask = valid & (k.speed <= idle_thr)
    idle_periods = [(float(k.t[a]), float(k.t[b - 1])) for a, b in _runs(idle_mask)
                    if k.t[b - 1] - k.t[a] >= mcfg["idle_min_s"]]
    idle_time = sum(b - a for a, b in idle_periods)
    auto_end = match_start + gcfg["auto_s"]
    auto = valid & (k.t <= auto_end)
    auto_dist = float(step[(auto[1:] & auto[:-1])].sum()) if len(step) else 0.0
    t_move = None
    am = np.flatnonzero(auto & (k.speed > idle_thr))
    if len(am):
        t_move = float(k.t[am[0]] - match_start)
    coverage = 100.0 * valid.sum() / max(1, int(round(match_len * (1 / max(np.median(dt[1:]) if len(dt) > 1 else 1, 1e-3)))))
    return RobotMetrics(
        label=label, team=team, color=color, unit=k.unit, coverage_pct=float(min(coverage, 100.0)),
        distance=distance,
        avg_speed=float(sp[moving].mean()) if moving.any() else 0.0,
        p90_speed=float(np.percentile(sp, 90)) if len(sp) else 0.0,
        max_speed=float(sp.max()) if len(sp) else 0.0,
        moving_pct=100.0 * float(moving.sum()) / n_valid,
        idle_pct=100.0 * idle_time / max(match_len, 1e-6),
        idle_periods=idle_periods, auto_distance=auto_dist, auto_time_to_move_s=t_move,
    )


def add_zone_metrics(m: RobotMetrics, k: Kinematics, cfg: dict[str, Any], match_start: float, match_len: float) -> None:
    f = cfg["field"]
    zones = alliance_zones(f, m.color)
    in_match = k.valid & (k.t >= match_start) & (k.t <= match_start + match_len)
    z = zone_of(k.xy, zones)
    dt = 1.0 / max(1e-6, 1.0 / np.median(np.diff(k.t))) if len(k.t) > 1 else 0.0
    m.zone_time_s = {name: float((in_match & (z == name)).sum() * dt) for name in zones}
    eg = in_match & (k.t >= match_start + match_len - cfg["game"]["endgame_s"])
    if eg.any():
        m.endgame_in_target_pct = 100.0 * float(np.isin(z[eg], f["endgame_target_zones"]).mean())
    # zone cycles: collect-zone visit followed by a score-zone visit
    state, cycles, last = "score", 0, ""
    for zz in z[in_match]:
        if zz == last or zz == "":
            continue
        last = zz
        if zz in f["cycle_collect_zones"]:
            state = "collect"
        elif zz in f["cycle_score_zones"] and state == "collect":
            cycles += 1
            state = "score"
    m.zone_cycles = cycles


def add_contact_metrics(ms: list[RobotMetrics], ks: list[Kinematics], cfg: dict[str, Any], homography: bool,
                        robot_px: float, match_start: float, match_len: float) -> None:
    """Contact = robots of opposite colour within contact distance. The robot that is in its own
    scoring half is the one 'receiving' defense; the other is 'giving'."""
    mc = cfg["metrics"]
    thr = mc["contact_dist_m"] if homography else mc["contact_dist_px_frac"] * robot_px
    L = cfg["field"]["length_m"]
    for i, (mi, ki) in enumerate(zip(ms, ks)):
        for j, (mj, kj) in enumerate(zip(ms, ks)):
            if j <= i or mi.color == mj.color or not len(ki.t) or not len(kj.t):
                continue
            t0, t1 = max(ki.t[0], kj.t[0], match_start), min(ki.t[-1], kj.t[-1], match_start + match_len)
            if t1 <= t0:
                continue
            grid = np.arange(t0, t1, 0.1)
            pi = np.stack([np.interp(grid, ki.t, ki.xy[:, 0]), np.interp(grid, ki.t, ki.xy[:, 1])], 1)
            pj = np.stack([np.interp(grid, kj.t, kj.xy[:, 0]), np.interp(grid, kj.t, kj.xy[:, 1])], 1)
            vi = np.interp(grid, ki.t, ki.valid.astype(float)) > 0.5
            vj = np.interp(grid, kj.t, kj.valid.astype(float)) > 0.5
            close = (np.hypot(*(pi - pj).T) < thr) & vi & vj
            for a, b in _runs(close):
                dur = (b - a) * 0.1
                if dur < mc["contact_min_s"]:
                    continue
                mi.contact_s += dur
                mj.contact_s += dur
                if homography:
                    x = float(pi[a:b, 0].mean())
                    # blue scores on the low-x half (zones are blue-relative)
                    in_blue_half = x < L / 2
                    blue, red = (mi, mj) if mi.color == "blue" else (mj, mi)
                    if in_blue_half:
                        blue.defense_received_s += dur
                        red.defense_given_s += dur
                    else:
                        red.defense_received_s += dur
                        blue.defense_given_s += dur
