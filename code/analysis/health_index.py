"""Pure scoring engine for underground cable Health Index and risk.

No DB, no Streamlit. All thresholds come from criteria.py. Functions return
None where input is missing so callers can apply label fallbacks.
"""

import criteria

# Exact 5x5 risk matrix mirrored from the UG.py UI (rows = likelihood,
# cols = consequence 1..5).
RISK_MATRIX = {
    5: ["Medium", "High",   "High",     "Critical", "Critical"],
    4: ["Medium", "Medium", "High",     "High",     "Critical"],
    3: ["Low",    "Medium", "Medium",   "High",     "High"],
    2: ["Low",    "Low",    "Medium",   "Medium",   "High"],
    1: ["Low",    "Low",    "Low",      "Medium",   "Medium"],
}


def score_measurement(parameter, value, voltage_class="MV", pattern=None):
    """Continuous 0-100 condition score for one measured value, or None."""
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    table = criteria.CRITERIA.get(parameter)
    if table is None:
        return None
    spec = table.get(voltage_class) or table.get("both")
    if spec is None:
        return None
    score = criteria.interpolate(value, spec["anchors"])
    if parameter == "pd" and pattern:
        score *= criteria.PD_PATTERN_FACTOR.get(str(pattern).lower(), 1.0)
    return round(max(0.0, min(100.0, score)), 1)


def score_label(label):
    """Fallback score for a qualitative Normal/Monitor/Abnormal label."""
    return criteria.LABEL_SCORE.get(label, 100.0)


def weighted_average(pairs):
    """Weighted average of (score, weight); skips None scores. None if empty."""
    num = den = 0.0
    for score, weight in pairs:
        if score is None:
            continue
        num += score * weight
        den += weight
    return round(num / den, 1) if den else None


def component_hi(pairs):
    """Component Health Index = weighted average of its sub-factor scores."""
    result = weighted_average(pairs)
    return result if result is not None else 0.0


def overall_hi(component_scores, weights):
    """Overall HI = weighted average of the 6 component scores."""
    result = weighted_average(list(zip(component_scores, weights)))
    return result if result is not None else 0.0


def health_band(hi):
    """Map overall HI (0-100) to a CIGRE-style condition grade."""
    if hi >= 85:
        return "Very Good"
    if hi >= 70:
        return "Good"
    if hi >= 50:
        return "Fair"
    if hi >= 30:
        return "Poor"
    return "Very Poor"


def likelihood(hi):
    """Map a health score (0-100) to failure likelihood 1 (best) - 5 (worst)."""
    if hi >= 80:
        return 1
    if hi >= 65:
        return 2
    if hi >= 50:
        return 3
    if hi >= 35:
        return 4
    return 5


def criticality(voltage_class="MV", redundancy="partial", load_factor=0.5):
    """Consequence 1-5 from asset criticality (voltage, redundancy, load)."""
    vf = 5 if str(voltage_class).upper() == "HV" else 3
    rmap = {"meshed": 1, "n-1": 1, "partial": 3, "radial": 5, "none": 5}
    rf = rmap.get(str(redundancy).lower(), 3)
    if load_factor is None:
        lf = 3
    elif load_factor > 0.66:
        lf = 5
    elif load_factor >= 0.33:
        lf = 3
    else:
        lf = 1
    # Weighting: voltage dominates consequence, then redundancy, then load.
    score = 0.5 * vf + 0.3 * rf + 0.2 * lf
    return max(1, min(5, int(round(score))))


def risk_level(l, c):
    l = max(1, min(5, int(l)))
    c = max(1, min(5, int(c)))
    return RISK_MATRIX[l][c - 1]


def risk(hi, consequence):
    consequence = max(1, min(5, int(consequence)))
    l = likelihood(hi)
    return {
        "likelihood": l,
        "consequence": consequence,
        "score": l * consequence,
        "level": risk_level(l, consequence),
    }


def priority(overall_hi_value, consequence):
    """Maintenance priority rank; higher = fix first."""
    overall_hi_value = max(0.0, min(100.0, overall_hi_value))
    return round((100.0 - overall_hi_value) * consequence, 1)


# ── Predictive degradation / remaining-life ──────────────────────────────────
# A simple linear-extrapolation forecast: fit the slope of HI vs time from past
# assessments, then project when HI will cross a condition threshold. This turns
# the assessment from "current condition" into a forward-looking estimate so
# engineers can act before a failure, not just after a bad reading.

# HI at or below this is treated as end-of-serviceable-life (CIGRE "Poor" floor).
END_OF_LIFE_HI = 30.0


def _normalize(history):
    """(date|ordinal, hi) pairs -> [(day_float, hi_float)], dropping Nones."""
    pts = []
    for d, hi in history:
        if d is None or hi is None:
            continue
        day = d.toordinal() if hasattr(d, "toordinal") else float(d)
        pts.append((float(day), float(hi)))
    return pts


def _fit(pts):
    """Least-squares fit of HI vs day. Returns (slope_per_day, r_squared) or
    (None, None) if it can't be fit (< 2 points or zero time span)."""
    n = len(pts)
    if n < 2:
        return None, None
    sx = sum(x for x, _ in pts)
    sy = sum(y for _, y in pts)
    sxx = sum(x * x for x, _ in pts)
    sxy = sum(x * y for x, y in pts)
    denom = n * sxx - sx * sx
    if denom == 0:  # all assessments on the same day
        return None, None
    slope = (n * sxy - sx * sy) / denom
    intercept = (sy - slope * sx) / n
    # Coefficient of determination: how well the straight line explains the HIs.
    mean_y = sy / n
    ss_tot = sum((y - mean_y) ** 2 for _, y in pts)
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in pts)
    r2 = 1.0 if ss_tot == 0 else max(0.0, 1.0 - ss_res / ss_tot)
    return slope, r2


def degradation_rate(history):
    """HI loss per year from dated assessments via least-squares linear fit.

    `history` is an iterable of (date, hi) where date is a datetime.date /
    datetime or an ordinal-day int, and hi is a 0-100 score. Returns the
    degradation rate in HI points per year (positive = getting worse,
    negative = improving), or None if there are fewer than 2 usable points
    or all points share the same date.
    """
    slope_per_day, _ = _fit(_normalize(history))
    if slope_per_day is None:
        return None
    # Slope is HI change per day; degradation is the decline, so negate.
    return round(-slope_per_day * 365.25, 2)


def confidence(n_points, r_squared):
    """Qualitative trust in a forecast from sample size and goodness of fit.

    Two points always fit a line perfectly (R^2 = 1) yet corroborate nothing,
    so they are capped at Low. Three or more points are graded by how well the
    straight line actually explains the readings.
    """
    if n_points is None or n_points < 2 or r_squared is None:
        return "None"
    if n_points == 2:
        return "Low"
    if n_points >= 4 and r_squared >= 0.75:
        return "High"
    if r_squared >= 0.4:
        return "Medium"
    return "Low"


def remaining_life(current_hi, rate_per_year, threshold=END_OF_LIFE_HI):
    """Years until HI declines from current_hi to threshold at rate_per_year.

    Returns 0.0 if already at/below threshold, None if not degrading
    (rate <= 0, i.e. stable or improving — no predicted end of life).
    """
    if current_hi is None or rate_per_year is None:
        return None
    if current_hi <= threshold:
        return 0.0
    if rate_per_year <= 0:
        return None
    return round((current_hi - threshold) / rate_per_year, 1)


def forecast(history, threshold=END_OF_LIFE_HI):
    """Bundle the prediction for one asset from its assessment history.

    Returns a dict with current_hi, rate_per_year, remaining_years, and a
    human label. `remaining_years` is None when no end of life is predicted
    (stable/improving) or when history is too short to forecast.
    """
    pts = _normalize(history)
    pts.sort(key=lambda p: p[0])
    current = pts[-1][1] if pts else None
    slope_per_day, r2 = _fit(pts)
    rate = None if slope_per_day is None else round(-slope_per_day * 365.25, 2)
    years = remaining_life(current, rate, threshold)
    conf = confidence(len(pts), r2)
    if len(pts) < 2:
        label = "Insufficient history"
    elif rate is not None and rate <= 0:
        label = "Stable / improving"
    elif years == 0.0:
        label = "Past end of life"
    elif years is not None and years <= 1:
        label = "Critical (< 1 yr)"
    elif years is not None and years <= 3:
        label = "Monitor (1-3 yr)"
    else:
        label = "Healthy (> 3 yr)"
    return {
        "current_hi": current,
        "rate_per_year": rate,
        "remaining_years": years,
        "label": label,
        "confidence": conf,
        "r_squared": None if r2 is None else round(r2, 3),
        "n_points": len(pts),
    }
