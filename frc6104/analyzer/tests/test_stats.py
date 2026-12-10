from pathlib import Path

import numpy as np

from analyzer.config import DATA_DIR
from analyzer.stats.fuel import alliance_fuel, compute_fuel_stats
from analyzer.stats.matches import Match, load_matches, team_record
from analyzer.stats.opr import compute_ratings
from analyzer.stats.tba_matches import parse_breakdown

FIX = Path(__file__).parent / "fixtures"
CSV = DATA_DIR / "2026isios_matches.csv"


def test_opr_toy_exact():
    # 6 teams with true contributions; every alliance score is the exact sum -> OPR recovers them.
    truth = {1: 10, 2: 20, 3: 30, 4: 40, 5: 50, 6: 60}
    combos = [((1, 2, 3), (4, 5, 6)), ((1, 4, 5), (2, 3, 6)), ((1, 2, 6), (3, 4, 5)),
              ((1, 3, 5), (2, 4, 6)), ((2, 5, 6), (1, 3, 4)), ((3, 5, 6), (1, 2, 4))]
    ms = [Match(f"m{i}", "qm", i, 1, r, b, sum(truth[t] for t in r), sum(truth[t] for t in b))
          for i, (r, b) in enumerate(combos)]
    res = compute_ratings(ms)
    for t, v in truth.items():
        assert abs(res.opr[t] - v) < 1e-6


def test_real_record_6104():
    ms = load_matches(CSV)
    rec = team_record(ms, 6104)
    assert rec.played == 9 and (rec.wins, rec.losses, rec.ties) == (3, 6, 0)
    assert rec.matches == ["qm5", "qm10", "qm13", "qm19", "qm27", "qm32", "qm42", "qm46", "qm49"]


def test_breakdown_parser_qm5():
    bd = parse_breakdown((FIX / "tba_match_2026isios_qm5.html").read_text(encoding="utf-8"))
    red, blue = alliance_fuel(bd["red"]), alliance_fuel(bd["blue"])
    # Per-period FUEL must add up to the official "Total Fuel Points" (1 pt per FUEL).
    assert red["total"] == bd["red"]["Total Fuel Points"] == 50
    assert blue["total"] == bd["blue"]["Total Fuel Points"] == 73
    assert bd["red"]["Total Score"] == 50 and bd["blue"]["Total Score"] == 73


def test_fuel_split_conserves_alliance_totals():
    ms = load_matches(CSV)
    m = next(x for x in ms if x.key == "2026isios_qm5")
    bd = parse_breakdown((FIX / "tba_match_2026isios_qm5.html").read_text(encoding="utf-8"))
    fs = compute_fuel_stats(ms, {m.key: bd})
    for color, total in (("red", 50), ("blue", 73)):
        s = sum(e.est_fuel["total"] for e in fs.per_match[m.key] if e.color == color)
        assert abs(s - total) < 1e-6
