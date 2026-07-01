import health_index as hi


def test_ir_higher_resistance_scores_higher():
    # Problem #1: 480 MOhm must score lower than 6500 MOhm.
    assert hi.score_measurement("ir", 480) < hi.score_measurement("ir", 6500)


def test_pd_internal_worse_than_corona_same_magnitude():
    internal = hi.score_measurement("pd", 30, voltage_class="MV", pattern="internal")
    corona = hi.score_measurement("pd", 30, voltage_class="MV", pattern="corona")
    assert internal < corona


def test_pd_hv_stricter_than_mv():
    # 60 pC is Action for HV (>50) but still Monitor band for MV.
    assert hi.score_measurement("pd", 60, voltage_class="HV") < \
           hi.score_measurement("pd", 60, voltage_class="MV")


def test_tan_delta_percent_bands():
    # Tan delta is in PERCENT (IEEE 400.2-2013 Table 2): <0.4 good, 0.4-5 monitor, >=10 action floor.
    assert hi.score_measurement("tan_delta", 0.1) == 100      # excellent XLPE
    assert hi.score_measurement("tan_delta", 10.0) <= 20      # action floor
    assert hi.score_measurement("tan_delta", 0.8) < hi.score_measurement("tan_delta", 0.3)


def test_score_measurement_none_returns_none():
    assert hi.score_measurement("ir", None) is None


def test_score_label_fallback():
    assert hi.score_label("Normal") == 100.0
    assert hi.score_label("Abnormal") == 20.0


def test_weighted_average_skips_none():
    # (100, w2) and (None, w1) -> 100
    assert hi.weighted_average([(100.0, 30), (None, 70)]) == 100.0


def test_weighted_average_basic():
    assert hi.weighted_average([(80.0, 50), (60.0, 50)]) == 70.0


def test_health_band_thresholds():
    assert hi.health_band(90) == "Very Good"
    assert hi.health_band(75) == "Good"
    assert hi.health_band(60) == "Fair"
    assert hi.health_band(40) == "Poor"
    assert hi.health_band(10) == "Very Poor"


def test_likelihood_inverse_of_health():
    assert hi.likelihood(90) == 1
    assert hi.likelihood(30) == 5


def test_criticality_hv_radial_worse_than_mv_meshed():
    hv = hi.criticality(voltage_class="HV", redundancy="radial", load_factor=0.9)
    mv = hi.criticality(voltage_class="MV", redundancy="meshed", load_factor=0.2)
    assert hv > mv
    assert 1 <= hv <= 5 and 1 <= mv <= 5


def test_risk_level_matches_matrix():
    assert hi.risk_level(5, 5) == "Critical"
    assert hi.risk_level(1, 1) == "Low"
    assert hi.risk_level(3, 3) == "Medium"


def test_priority_worse_health_higher_priority():
    assert hi.priority(40, 4) > hi.priority(90, 4)


def test_risk_returns_consistent_dict():
    r = hi.risk(45, 4)
    assert r["likelihood"] == hi.likelihood(45)
    assert r["consequence"] == 4
    assert r["score"] == r["likelihood"] * 4
    assert r["level"] == hi.risk_level(r["likelihood"], 4)


def test_risk_clamps_out_of_range_consequence():
    r = hi.risk(50, 0)
    assert r["consequence"] == 1  # clamped into 1-5


def test_score_measurement_unknown_parameter_returns_none():
    assert hi.score_measurement("not_a_real_parameter", 100) is None


def test_overall_and_component_hi():
    assert hi.component_hi([(80.0, 50), (60.0, 50)]) == 70.0
    assert hi.overall_hi([90.0, 70.0], [50, 50]) == 80.0
    assert hi.component_hi([(None, 10)]) == 0.0  # None -> 0.0 floor


# ── Predictive remaining-life ────────────────────────────────────────────────
from datetime import date


def test_degradation_rate_detects_decline():
    # Lost 10 HI points over ~1 year -> ~10 points/year degradation.
    rate = hi.degradation_rate([(date(2024, 1, 1), 90), (date(2025, 1, 1), 80)])
    assert 9.5 < rate < 10.5


def test_degradation_rate_negative_when_improving():
    rate = hi.degradation_rate([(date(2024, 1, 1), 70), (date(2025, 1, 1), 80)])
    assert rate < 0


def test_degradation_rate_needs_two_points():
    assert hi.degradation_rate([(date(2025, 1, 1), 80)]) is None
    assert hi.degradation_rate([]) is None


def test_degradation_rate_same_date_returns_none():
    assert hi.degradation_rate([(date(2025, 1, 1), 80), (date(2025, 1, 1), 60)]) is None


def test_remaining_life_projects_to_threshold():
    # HI 80, losing 10/yr, end-of-life at 30 -> (80-30)/10 = 5 years.
    assert hi.remaining_life(80, 10, threshold=30) == 5.0


def test_remaining_life_none_when_not_degrading():
    assert hi.remaining_life(80, 0) is None
    assert hi.remaining_life(80, -5) is None


def test_remaining_life_zero_when_past_threshold():
    assert hi.remaining_life(25, 10, threshold=30) == 0.0


def test_forecast_bundles_prediction():
    f = hi.forecast([(date(2023, 1, 1), 90), (date(2024, 1, 1), 80),
                     (date(2025, 1, 1), 70)])
    assert f["current_hi"] == 70
    assert f["rate_per_year"] > 0
    assert f["remaining_years"] is not None
    assert f["label"] in ("Healthy (> 3 yr)", "Monitor (1-3 yr)", "Critical (< 1 yr)")


def test_forecast_insufficient_history_label():
    f = hi.forecast([(date(2025, 1, 1), 70)])
    assert f["label"] == "Insufficient history"
    assert f["remaining_years"] is None


def test_forecast_stable_label():
    f = hi.forecast([(date(2024, 1, 1), 80), (date(2025, 1, 1), 82)])
    assert f["label"] == "Stable / improving"


def test_confidence_two_points_capped_low():
    # Two points fit perfectly (R^2=1) but must not be trusted as High.
    assert hi.confidence(2, 1.0) == "Low"


def test_confidence_clean_long_trend_is_high():
    assert hi.confidence(5, 0.95) == "High"


def test_confidence_noisy_trend_is_low():
    assert hi.confidence(4, 0.2) == "Low"


def test_confidence_none_without_data():
    assert hi.confidence(1, None) == "None"
    assert hi.confidence(None, None) == "None"


def test_forecast_reports_confidence_and_fit():
    # Perfectly linear 3-point decline -> R^2 ~ 1, Medium confidence (n==3).
    f = hi.forecast([(date(2023, 1, 1), 90), (date(2024, 1, 1), 80),
                     (date(2025, 1, 1), 70)])
    assert f["confidence"] == "Medium"
    assert f["r_squared"] >= 0.99
    assert f["n_points"] == 3


def test_forecast_noisy_history_lowers_confidence():
    # Same endpoints but a non-monotonic middle -> worse fit than the clean run.
    clean = hi.forecast([(date(2022, 1, 1), 95), (date(2023, 1, 1), 85),
                         (date(2024, 1, 1), 75), (date(2025, 1, 1), 65)])
    noisy = hi.forecast([(date(2022, 1, 1), 95), (date(2023, 1, 1), 60),
                         (date(2024, 1, 1), 90), (date(2025, 1, 1), 65)])
    assert noisy["r_squared"] < clean["r_squared"]
