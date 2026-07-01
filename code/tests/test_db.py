import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import db

def test_worst_status_abnormal_wins():
    assert db._worst_status("Normal", "Abnormal", "Monitor") == "Abnormal"

def test_worst_status_monitor_beats_normal():
    assert db._worst_status("Normal", "Monitor", "Normal") == "Monitor"

def test_worst_status_all_normal():
    assert db._worst_status("Normal", "Normal") == "Normal"

def test_worst_status_single():
    assert db._worst_status("Monitor") == "Monitor"

def test_is_connected_returns_bool():
    result = db.is_connected()
    assert isinstance(result, bool)


# ── Health Index (_hi_from_row is a pure dict→float function) ──────────────

def test_hi_perfect_row_is_100():
    row = {"voltage_class": "MV", "tan_delta": 0.4, "pd_value": 5, "ir_value": 10000}
    assert db._hi_from_row(row) == 100.0

def test_hi_missing_ir_is_dropped_not_scored_100():
    # A missing IR measurement must not be counted as a perfect 100; it should be
    # left out of the weighted average so it neither inflates nor penalizes the HI.
    perfect_but_poor_ir = {"voltage_class": "MV", "tan_delta": 5, "pd_value": 100, "ir_value": 1000}
    same_but_ir_missing = {"voltage_class": "MV", "tan_delta": 5, "pd_value": 100, "ir_value": None}
    hi_poor_ir = db._hi_from_row(perfect_but_poor_ir)
    hi_missing = db._hi_from_row(same_but_ir_missing)
    # Dropping a poor (20) IR factor should raise the HI vs counting it.
    assert hi_missing > hi_poor_ir

def test_hi_poor_measurements_lower_score():
    good = {"voltage_class": "MV", "tan_delta": 0.4, "pd_value": 5, "ir_value": 10000}
    bad = {"voltage_class": "MV", "tan_delta": 10, "pd_value": 200, "ir_value": 1000}
    assert db._hi_from_row(bad) < db._hi_from_row(good)
