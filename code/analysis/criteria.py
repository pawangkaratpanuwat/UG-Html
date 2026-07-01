"""Severity-criteria tables for underground cable condition scoring.

Each parameter maps a measured value to a 0-100 condition score by
piecewise-linear interpolation between anchor points. Anchor scores follow the
IEEE/IEC/CIGRE/NETA band convention: No-Action = 100, Further-Study/Monitor = 60,
Action = 20, with a saturation anchor at the open end of each band.

Pure data + one helper. No DB, no Streamlit imports.
"""

# --- Condition-score anchors -------------------------------------------------
# Each spec: {"anchors": [(value, score), ...] sorted by value ascending,
#             "source": "<standard citation>"}
# Use voltage-class key "both" when MV and HV share thresholds.

CRITERIA = {
    # Tan delta, VLF 0.1 Hz, mean @ U0, units PERCENT (%). Higher = worse. Same MV/HV.
    # IEEE 400.2-2013 Table 2 (PE/XLPE) bands in %: <0.4 No-Action, 0.4-5 Further-Study, >5 Action.
    "tan_delta": {
        "both": {
            "anchors": [(0.4, 100), (5, 60), (10, 20)],
            "source": "IEEE 400.2-2013 Table 2 (PE/XLPE, 0.1Hz VLF), mean Tan-delta @U0 (percent)",
        },
    },
    # Partial discharge magnitude, pC. Higher = worse. MV looser than HV.
    # NOTE: absolute pC field-condition bands are NOT codified by standard — IEC
    # 60502-2 / 60840 specify *factory* PD limits and IEEE 400.3 is a how-to-test
    # guide. These are an engineering heuristic informed by those documents; pC is
    # also calibration-/sensor-/length-dependent, so the PD pattern factor matters.
    "pd": {
        "MV": {
            "anchors": [(5, 100), (100, 60), (200, 20)],
            "source": "Heuristic informed by IEC 60502-2 / CIGRE TB 815 (MV ~22 kV); field pC bands not codified",
        },
        "HV": {
            "anchors": [(5, 100), (50, 60), (100, 20)],
            "source": "Heuristic informed by IEC 60840 / CIGRE TB 815 (HV ~115 kV); field pC bands not codified",
        },
    },
    # Insulation resistance, DC, MOhm. Higher = better. Same MV/HV.
    # NOTE: heuristic thresholds — NOT temperature- or length-normalized (both
    # dominate cable IR). IEEE 43 covers rotating machines, not cables, so it is
    # only loosely indicative here.
    "ir": {
        "both": {
            "anchors": [(1000, 20), (5500, 60), (10000, 100)],
            "source": "Engineering heuristic (DC IR, MOhm); not temperature/length-normalized",
        },
    },
    # IR-thermography delta-T vs reference, deg C. Higher = worse. Same MV/HV.
    "thermo_dt": {
        "both": {
            "anchors": [(1, 100), (3, 80), (15, 50), (30, 20)],
            "source": "NETA MTS-2019 Table 100.18 (delta-T, deg C)",
        },
    },
    # Sheath/bonding current as % of load current. Higher = worse. Same MV/HV.
    "sheath_ratio": {
        "both": {
            "anchors": [(10, 100), (20, 60), (40, 20)],
            "source": "IEEE 575-2014 / CIGRE TB 283 (sheath/load current, %)",
        },
    },
}

# PD pattern severity multiplier applied after magnitude scoring.
PD_PATTERN_FACTOR = {"none": 1.0, "corona": 0.9, "surface": 0.7, "internal": 0.4}

# Qualitative label -> condition score (fallback for legacy records / visual).
LABEL_SCORE = {"Normal": 100.0, "Monitor": 60.0, "Abnormal": 20.0}


def interpolate(value, anchors):
    """Piecewise-linear interpolation over (value, score) anchors.

    anchors must be sorted by value ascending. Clamps below the first and above
    the last anchor. Works whether score increases or decreases with value.
    """
    if value <= anchors[0][0]:
        return float(anchors[0][1])
    if value >= anchors[-1][0]:
        return float(anchors[-1][1])
    for (x0, s0), (x1, s1) in zip(anchors, anchors[1:]):
        if x0 <= value <= x1:
            if x1 == x0:
                return float(s1)
            return float(s0 + (s1 - s0) * (value - x0) / (x1 - x0))
    raise ValueError("interpolate: value not covered by anchors (anchors must be strictly ascending)")
