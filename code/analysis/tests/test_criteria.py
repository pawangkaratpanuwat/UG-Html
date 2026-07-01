import criteria


def test_interpolate_clamps_below_first_anchor():
    anchors = [(4, 100), (50, 60), (100, 20)]
    assert criteria.interpolate(0, anchors) == 100


def test_interpolate_clamps_above_last_anchor():
    anchors = [(4, 100), (50, 60), (100, 20)]
    assert criteria.interpolate(500, anchors) == 20


def test_interpolate_hits_exact_anchor():
    anchors = [(4, 100), (50, 60), (100, 20)]
    assert criteria.interpolate(50, anchors) == 60


def test_interpolate_linear_midpoint():
    # halfway between (4,100) and (50,60) at value 27 -> ~80
    anchors = [(4, 100), (50, 60), (100, 20)]
    assert criteria.interpolate(27, anchors) == 80.0


def test_every_parameter_has_anchors_and_source():
    for param, by_class in criteria.CRITERIA.items():
        for vclass, spec in by_class.items():
            assert spec["anchors"], f"{param}/{vclass} has no anchors"
            assert spec["source"], f"{param}/{vclass} missing source citation"
            xs = [a[0] for a in spec["anchors"]]
            assert xs == sorted(xs), f"{param}/{vclass} anchors not sorted by value"
            assert len(set(xs)) == len(xs), f"{param}/{vclass} has duplicate anchor values"


def test_interpolate_increasing_score_path():
    # ir anchors increase with value: 480 MOhm must score lower than 6500 MOhm.
    ir_anchors = criteria.CRITERIA["ir"]["both"]["anchors"]
    assert criteria.interpolate(480, ir_anchors) < criteria.interpolate(6500, ir_anchors)
    assert criteria.interpolate(5500, ir_anchors) == 60


def test_pd_has_mv_and_hv():
    assert "MV" in criteria.CRITERIA["pd"]
    assert "HV" in criteria.CRITERIA["pd"]


def test_pattern_factor_internal_is_worst():
    pf = criteria.PD_PATTERN_FACTOR
    assert pf["internal"] < pf["surface"] < pf["corona"] < pf["none"]


def test_label_score_ordering():
    ls = criteria.LABEL_SCORE
    assert ls["Normal"] > ls["Monitor"] > ls["Abnormal"]
