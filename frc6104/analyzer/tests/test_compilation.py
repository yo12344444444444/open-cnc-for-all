"""Unit tests for the livestream match finder (frc6104/compilation/make_compilation.py)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "make_compilation", Path(__file__).resolve().parents[2] / "compilation" / "make_compilation.py")
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)


def test_parse_match_number():
    assert mc.parse_match_number("Qualification 42 of 54", 54) == 42
    assert mc.parse_match_number("QUALIFICATION MATCH 7", 54) == 7
    assert mc.parse_match_number("12 of 54", 54) == 12
    assert mc.parse_match_number("Qualification 99", 54) is None
    assert mc.parse_match_number("Playoff 3", 54) is None


def test_clusters_pick_longest_run():
    det = [(t, 5) for t in range(100, 330, 4)] + [(900, 5), (904, 5), (908, 5)] + [(t, 6) for t in range(400, 620, 4)]
    found = mc.clusters_by_match(det)
    assert found[5] == (100, 328) and found[6] == (400, 616)
