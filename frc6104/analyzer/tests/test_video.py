"""End-to-end on a synthetic match with known truth: speeds, shots, BPS, cycles, identification."""
from pathlib import Path

import pytest

from analyzer.config import deep_merge, load_config
from analyzer.stats.matches import Match
from analyzer.tests.synth import burst, make_robots, render
from analyzer.video.pipeline import analyze_video


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    path = tmp_path_factory.mktemp("synth") / "match.mp4"
    render(path)
    cfg = deep_merge(load_config(), {"game": {"teleop_s": 22.0, "auto_teleop_gap_s": 0.0},
                                     "video": {"match_start_s": "auto"}})
    m = Match("synth_qm5", "qm", 5, 1, (6104, 3211, 11905), (5715, 8223, 2679), 50, 73)
    return analyze_video(path, cfg, m)


def _true_bps(times):
    return len(times) / (times[-1] - times[0] + 1 / 15)


def test_match_start_detected(result):
    assert 4.0 <= result.match_start <= 5.5   # robots start moving at 5.0 s


def test_all_robots_identified(result):
    assert sorted(r["team"] for r in result.robots if r["team"]) == [2679, 3211, 5715, 6104, 8223, 11905]


def test_speed_within_10pct(result):
    truth = {rb.team: rb.speed / 2 for rb in make_robots()}   # analysis frame is half size
    for r in result.robots:
        assert abs(r["avg_speed"] - truth[r["team"]]) / truth[r["team"]] < 0.10, r["label"]


def test_shots_bps_cycles(result):
    by = {r["team"]: r for r in result.robots}
    truth = {rb.team: rb for rb in make_robots()}
    for team, bps_true, cyc_true in ((6104, _true_bps(burst(12, 5, 1 / 3)), 12.0),
                                     (5715, _true_bps(burst(15, 8, 0.25)), 10.0)):
        r = by[team]
        assert abs(r["shots"] - len(truth[team].shots)) <= 0.25 * len(truth[team].shots), team
        assert abs(r["bps_burst"] - bps_true) / bps_true < 0.15, team
        assert abs(r["cycle_median_s"] - cyc_true) < 1.0, team
    for team in (3211, 8223, 2679):          # non-shooters: at most a stray false positive
        assert (by[team]["shots"] or 0) <= 1, team


def test_fast(result):
    assert result.benchmark["decode_fps"] > 60
