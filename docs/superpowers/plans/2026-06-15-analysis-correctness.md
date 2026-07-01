# Analysis-Correctness (Standards-Grounded Health Index) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the ad-hoc Health Index / severity / risk logic with a pure, unit-tested, standards-grounded scoring engine that scores from actual measured values (IR MΩ, PD pC, Tan δ %, ΔT °C, sheath %), selects thresholds by voltage class (MV/HV), rolls up the 6 visible components from IEEE sub-factors, and computes criticality-based risk and a maintenance-priority rank.

**Architecture:** Two new **pure** modules under `code/analysis/` — `criteria.py` (threshold tables + interpolator, data only) and `health_index.py` (scoring functions). Neither imports DB or Streamlit. `db.py` is rewritten to call the engine **per asset** then aggregate; `UG.py` is structurally unchanged and only receives correct numbers plus two small display additions. Spec: [`docs/superpowers/specs/2026-06-15-analysis-correctness-design.md`](../specs/2026-06-15-analysis-correctness-design.md).

**Tech Stack:** Python 3, pytest. No new dependencies.

**Note on git:** `d:\Claude\UG` is not a git repo. Either run `git init` in `d:\Claude\UG` before starting (recommended), or skip the `git commit` step in each task and instead log progress in `versions/VERSION_LOG.md` per the project convention.

---

## File Structure

| File | Responsibility |
|---|---|
| `code/analysis/__init__.py` | marks package (empty) |
| `code/analysis/criteria.py` | NEW — severity-criteria tables + `interpolate()`; data + one helper, no logic branches |
| `code/analysis/health_index.py` | NEW — pure scoring: `score_measurement`, `score_label`, `weighted_average`, `component_hi`, `overall_hi`, `health_band`, `likelihood`, `criticality`, `risk_level`, `risk`, `priority` |
| `code/analysis/CRITERIA.md` | NEW — human-readable criteria reference with citations |
| `code/analysis/tests/conftest.py` | NEW — puts `code/analysis/` on `sys.path` for tests |
| `code/analysis/tests/test_criteria.py` | NEW — criteria tables well-formed; interpolation correct |
| `code/analysis/tests/test_health_index.py` | NEW — scoring functions match standards |
| `code/db.py` | MODIFY — add criticality columns; rewrite `calculate_health_scores()` to per-asset engine calls; delete `STATUS_SCORE` + hardcoded consequence |
| `code/UG.py` | MODIFY — add Criteria Reference panel + priority-ranked action plan |

---

## Task 1: Analysis package scaffold

**Files:**
- Create: `code/analysis/__init__.py`
- Create: `code/analysis/tests/conftest.py`

- [ ] **Step 1: Create the package marker**

Create `code/analysis/__init__.py` as an empty file (0 bytes).

- [ ] **Step 2: Create the test path helper**

Create `code/analysis/tests/conftest.py`:

```python
import sys, os
# Put code/analysis/ on the path so `import criteria` / `import health_index` work.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
```

- [ ] **Step 3: Verify pytest discovers the empty test dir**

Run from `code/analysis`:
```
python -m pytest tests/ -v
```
Expected: `no tests ran` (exit code 5) — confirms pytest + conftest load without import errors.

- [ ] **Step 4: Commit** (skip if no git)

```bash
git add code/analysis/__init__.py code/analysis/tests/conftest.py
git commit -m "chore: scaffold analysis package"
```

---

## Task 2: criteria.py — threshold tables + interpolator

**Files:**
- Create: `code/analysis/criteria.py`
- Create: `code/analysis/tests/test_criteria.py`

- [ ] **Step 1: Write the failing tests**

Create `code/analysis/tests/test_criteria.py`:

```python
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
    assert abs(criteria.interpolate(27, anchors) - 80) < 0.5


def test_every_parameter_has_anchors_and_source():
    for param, by_class in criteria.CRITERIA.items():
        for vclass, spec in by_class.items():
            assert spec["anchors"], f"{param}/{vclass} has no anchors"
            assert spec["source"], f"{param}/{vclass} missing source citation"
            xs = [a[0] for a in spec["anchors"]]
            assert xs == sorted(xs), f"{param}/{vclass} anchors not sorted by value"


def test_pd_has_mv_and_hv():
    assert "MV" in criteria.CRITERIA["pd"]
    assert "HV" in criteria.CRITERIA["pd"]


def test_pattern_factor_internal_is_worst():
    pf = criteria.PD_PATTERN_FACTOR
    assert pf["internal"] < pf["surface"] < pf["corona"] < pf["none"]


def test_label_score_ordering():
    ls = criteria.LABEL_SCORE
    assert ls["Normal"] > ls["Monitor"] > ls["Abnormal"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run from `code/analysis`:
```
python -m pytest tests/test_criteria.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'criteria'`.

- [ ] **Step 3: Create `code/analysis/criteria.py`**

```python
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
    # Tan delta, VLF 0.1 Hz, mean @ U0, units x1e-3. Higher = worse. Same MV/HV.
    "tan_delta": {
        "both": {
            "anchors": [(4, 100), (50, 60), (100, 20)],
            "source": "IEEE 400.2-2013 Table 2 (PE/XLPE, 0.1Hz VLF), mean Tan-delta @U0 (x1e-3)",
        },
    },
    # Partial discharge magnitude, pC. Higher = worse. MV looser than HV.
    "pd": {
        "MV": {
            "anchors": [(5, 100), (100, 60), (200, 20)],
            "source": "IEC 60502-2 / IEEE 400.3-2006 / CIGRE TB 815 (MV 22 kV)",
        },
        "HV": {
            "anchors": [(5, 100), (50, 60), (100, 20)],
            "source": "IEC 60840 / IEEE 400.3-2006 / CIGRE TB 815 (HV 115 kV)",
        },
    },
    # Insulation resistance, DC, MOhm. Higher = better. Same MV/HV.
    "ir": {
        "both": {
            "anchors": [(1000, 20), (5500, 60), (10000, 100)],
            "source": "IEEE 400-2012 / IEEE 43 (DC IR, MOhm)",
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
    return float(anchors[-1][1])
```

- [ ] **Step 4: Run tests to verify they pass**

Run from `code/analysis`:
```
python -m pytest tests/test_criteria.py -v
```
Expected: 8 tests PASS.

- [ ] **Step 5: Commit** (skip if no git)

```bash
git add code/analysis/criteria.py code/analysis/tests/test_criteria.py
git commit -m "feat: add severity-criteria tables with standard citations"
```

---

## Task 3: health_index.py — measurement scoring

**Files:**
- Create: `code/analysis/health_index.py`
- Create: `code/analysis/tests/test_health_index.py`

- [ ] **Step 1: Write the failing tests**

Create `code/analysis/tests/test_health_index.py`:

```python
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


def test_tan_delta_high_is_action():
    # mean Tan delta 60e-3 -> below 60, in Action region.
    assert hi.score_measurement("tan_delta", 60) <= 55


def test_score_measurement_none_returns_none():
    assert hi.score_measurement("ir", None) is None


def test_score_label_fallback():
    assert hi.score_label("Normal") == 100.0
    assert hi.score_label("Abnormal") == 20.0


def test_weighted_average_skips_none():
    # (100, w2) and (None, w1) -> 100
    assert hi.weighted_average([(100.0, 30), (None, 70)]) == 100.0


def test_weighted_average_basic():
    # 85*0.15 + 90*0.20 + 75*0.25 ... use simple two-term check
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run from `code/analysis`:
```
python -m pytest tests/test_health_index.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'health_index'`.

- [ ] **Step 3: Create `code/analysis/health_index.py`**

```python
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
    table = criteria.CRITERIA[parameter]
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
    score = 0.5 * vf + 0.3 * rf + 0.2 * lf
    return max(1, min(5, int(round(score))))


def risk_level(l, c):
    l = max(1, min(5, int(l)))
    c = max(1, min(5, int(c)))
    return RISK_MATRIX[l][c - 1]


def risk(hi, consequence):
    l = likelihood(hi)
    return {
        "likelihood": l,
        "consequence": consequence,
        "score": l * consequence,
        "level": risk_level(l, consequence),
    }


def priority(overall_hi_value, consequence):
    """Maintenance priority rank; higher = fix first."""
    return round((100.0 - overall_hi_value) * consequence, 1)
```

- [ ] **Step 4: Run tests to verify they pass**

Run from `code/analysis`:
```
python -m pytest tests/test_health_index.py -v
```
Expected: all tests PASS.

- [ ] **Step 5: Commit** (skip if no git)

```bash
git add code/analysis/health_index.py code/analysis/tests/test_health_index.py
git commit -m "feat: add pure standards-grounded scoring engine"
```

---

## Task 4: CRITERIA.md — auditable reference

**Files:**
- Create: `code/analysis/CRITERIA.md`

- [ ] **Step 1: Write the reference doc**

Create `code/analysis/CRITERIA.md` with the active thresholds and citations so an engineer can audit them. Content must match `criteria.py` exactly:

```markdown
# Condition-Scoring Criteria Reference

All scores are 0-100. Values between band edges are interpolated linearly.

## Tan delta (VLF 0.1 Hz, mean @ U0, x1e-3) — IEEE 400.2-2013 Table 2 (PE/XLPE)
| Value | Score |
|-------|-------|
| <= 4  | 100 (No Action) |
| 50    | 60 (Further Study) |
| >= 100| 20 (Action) |

## Partial discharge (pC) — IEEE 400.3-2006 / IEC 60270 / CIGRE TB 815
| Value | MV 22 kV (IEC 60502-2) | HV 115 kV (IEC 60840) |
|-------|------------------------|------------------------|
| <= 5  | 100 | 100 |
| mid   | 100 pC -> 60 | 50 pC -> 60 |
| high  | 200 pC -> 20 | 100 pC -> 20 |

Pattern multiplier (applied to PD score): none x1.0, corona x0.9, surface x0.7, internal x0.4.

## Insulation resistance (DC, MOhm) — IEEE 400-2012 / IEEE 43
| Value | Score |
|-------|-------|
| <= 1000   | 20 |
| 5500      | 60 |
| >= 10000  | 100 |

## IR thermography delta-T (deg C) — NETA MTS-2019 Table 100.18
| Value | Score |
|-------|-------|
| < 1   | 100 |
| 3     | 80 |
| 15    | 50 |
| >= 30 | 20 |

## Sheath / bonding current (% of load current) — IEEE 575-2014 / CIGRE TB 283
| Value | Score |
|-------|-------|
| <= 10 | 100 |
| 20    | 60 |
| >= 40 | 20 |

## Qualitative fallback (visual / legacy records)
Normal = 100, Monitor = 60, Abnormal = 20.
```

- [ ] **Step 2: Commit** (skip if no git)

```bash
git add code/analysis/CRITERIA.md
git commit -m "docs: add auditable criteria reference"
```

---

## Task 5: db.py — criticality columns

**Files:**
- Modify: `code/db.py` (the `create_tables()` migration block, after the existing `manholes` ALTER blocks near line 82-94)

- [ ] **Step 1: Add the migration**

In `code/db.py`, inside `create_tables()`, directly after the existing
`ALTER TABLE manholes ADD COLUMN phase ...` try/except block, add three more
try/except migrations:

```python
    for _ccol, _ctype in [
        ("voltage_class", "VARCHAR(10) DEFAULT 'MV'"),
        ("redundancy",    "VARCHAR(20) DEFAULT 'partial'"),
        ("load_factor",   "FLOAT DEFAULT 0.5"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE manholes ADD COLUMN {_ccol} {_ctype}")
        except Exception:
            pass
```

- [ ] **Step 2: Verify the app still starts and migrates**

Run from `d:\Claude\UG`:
```
python -c "import sys; sys.path.insert(0,'code'); import db; print('tables:', db.create_tables())"
```
Expected: `tables: True` (or `tables: False` if MySQL is not running — acceptable; the migration is idempotent and will run when MySQL is available).

- [ ] **Step 3: Commit** (skip if no git)

```bash
git add code/db.py
git commit -m "feat: add criticality columns to manholes table"
```

---

## Task 6: db.py — rewrite calculate_health_scores to use the engine

**Files:**
- Modify: `code/db.py` — replace the entire body of `calculate_health_scores()` (currently lines ~563-661); add `import sys, os` path insert + engine import at top of file if not present.

- [ ] **Step 1: Add the engine import near the top of `code/db.py`**

After the existing imports (line 5 `from datetime import date`), add:

```python
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "analysis"))
import criteria  # noqa: E402
import health_index as hix  # noqa: E402
```

(`sys` and `os` are already imported at the top of `db.py`; if not, add `import sys, os`.)

- [ ] **Step 2: Replace `calculate_health_scores()` entirely with the per-asset version**

Replace the whole function with:

```python
def calculate_health_scores(zone: str = None) -> dict:
    """Per-asset, standards-grounded component scores aggregated to zone level.

    For each manhole's latest inspection, score the IEEE sub-factors from
    measured values (ir_value MOhm, pd_value pC, tan_delta), falling back to the
    qualitative status label when a numeric value is absent. Roll up to the 6
    visible components, then average across assets. Consequence is derived from
    per-asset criticality (voltage_class, redundancy, load_factor).
    """
    conn = get_connection()
    if not conn:
        return {}
    cursor = conn.cursor(dictionary=True)

    where, params = "", []
    if zone and zone != "All Zones":
        where, params = "WHERE i.zone = %s", [zone]

    cursor.execute(f"""
        SELECT i.*, m.has_joint, m.voltage_class, m.redundancy, m.load_factor
        FROM inspections i
        INNER JOIN (
            SELECT manhole_name, MAX(id) AS mid
            FROM inspections GROUP BY manhole_name
        ) latest ON i.manhole_name = latest.manhole_name AND i.id = latest.mid
        LEFT JOIN manholes m ON i.manhole_name = m.name
        {where}
    """, params)
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return {}

    def worst_label(*vals):
        rank = {"Abnormal": 2, "Monitor": 1, "Normal": 0}
        present = [v for v in vals if v in rank]
        return max(present, key=lambda s: rank[s]) if present else "Normal"

    cur_year = date.today().year
    cable_l, joint_l, feeder_l, mh_l, aging_l = [], [], [], [], []
    cons_l = []

    for r in rows:
        vc = (r.get("voltage_class") or "MV").upper()

        # sub-factor scores: numeric when present, else label fallback
        s_tan = hix.score_measurement("tan_delta", r.get("tan_delta"), vc)
        s_pd = hix.score_measurement("pd", r.get("pd_value"), vc)
        if s_pd is None:
            s_pd = hix.score_label(r.get("pd_status", "Normal"))
        s_ir = hix.score_measurement("ir", r.get("ir_value"), vc)
        if s_ir is None:
            s_ir = hix.score_label("Normal")  # IR(DC) not labelled; neutral
        s_jacket = hix.score_label(
            worst_label(r.get("visual_jacket_a"), r.get("visual_jacket_b"), r.get("visual_jacket_c")))
        s_thermo = hix.score_label(r.get("ir_status", "Normal"))     # infrared thermography summary
        s_sheath = hix.score_label(r.get("current_status", "Normal"))  # sheath/current summary
        s_link = hix.score_label(r.get("link_box_status", "Normal"))

        # Cable = Tan d 30 / PD 30 / IR 10 / jacket 15 / thermo 15
        cable_l.append(hix.component_hi([
            (s_tan, 30), (s_pd, 30), (s_ir, 10), (s_jacket, 15), (s_thermo, 15)]))
        # Joint = PD 35 / thermo 30 / joint-visual 35 (use jacket visual as proxy)
        if r.get("has_joint"):
            joint_l.append(hix.component_hi([
                (s_pd, 35), (s_thermo, 30), (s_jacket, 35)]))
        # Feeder/Bonding = sheath 50 / link-box 30 / load-balance 20 (use current)
        feeder_l.append(hix.component_hi([
            (s_sheath, 50), (s_link, 30), (s_sheath, 20)]))
        # Manhole = overall visual 60 / structural 40 (use overall_status both)
        s_overall = hix.score_label(r.get("overall_status", "Normal"))
        mh_l.append(hix.component_hi([(s_overall, 60), (s_overall, 40)]))
        # Aging from mfg_year + design life by voltage class
        try:
            y = int(str(r.get("mfg_year")).strip())
            design_life = 40 if vc == "HV" else 30
            aging_l.append(max(0.0, (1 - (cur_year - y) / design_life) * 100))
        except Exception:
            pass

        cons_l.append(hix.criticality(
            voltage_class=vc,
            redundancy=r.get("redundancy") or "partial",
            load_factor=r.get("load_factor")))

    def mean(lst):
        return round(sum(lst) / len(lst), 1) if lst else 0.0

    scores = [
        mean(aging_l),                    # Health Index based on Aging
        mean(feeder_l),                   # Feeder Health Index
        mean(cable_l),                    # Cable Health Index
        mean(joint_l),                    # Joint Health Index
        mean(mh_l),                       # Manhole Health Index
        0.0,                              # Spare Part Availability (manual)
    ]
    consequence_each = max(cons_l) if cons_l else 3
    likelihood = [hix.likelihood(s) for s in scores]
    consequence = [consequence_each] * 6

    remarks = [
        f"Aging: {len(aging_l)} records, design life by voltage class",
        f"Feeder/bonding: {len(feeder_l)} assets",
        f"Cable: {len(cable_l)} assets (Tan d/PD/IR/visual/thermo)",
        f"Joint: {len(joint_l)} joint assets",
        f"Manhole: {len(mh_l)} assets",
        "Spare parts: manual input (no DB data)",
    ]

    return {
        "scores": scores,
        "likelihood": likelihood,
        "consequence": consequence,
        "remarks": remarks,
        "total": len(rows),
    }
```

- [ ] **Step 3: Confirm `STATUS_SCORE` and the hardcoded consequence are gone**

Run from `d:\Claude\UG`:
```
python -c "import io; t=open('code/db.py',encoding='utf-8').read(); print('STATUS_SCORE present:', 'STATUS_SCORE' in t); print('hardcoded cons present:', '[3, 4, 4, 5, 3, 2]' in t)"
```
Expected: `STATUS_SCORE present: False` and `hardcoded cons present: False`.
(If either prints True, delete the remaining occurrence — `STATUS_SCORE` only lived inside the old `calculate_health_scores`; `get_latest_health_scores` keeps its own `[3,4,4,5,3,2]` read-back default which is acceptable since it only reads previously-saved rows.)

- [ ] **Step 4: Smoke-test the function shape (no live DB required to verify import)**

Run from `d:\Claude\UG`:
```
python -c "import sys; sys.path.insert(0,'code'); import db; r=db.calculate_health_scores(); print('keys:', sorted(r.keys()) if r else 'empty (no DB or no rows) - OK')"
```
Expected: either `keys: ['consequence', 'likelihood', 'remarks', 'scores', 'total']` (DB has data) or `empty ... OK` (no DB/rows). Either confirms the import chain works.

- [ ] **Step 5: Commit** (skip if no git)

```bash
git add code/db.py
git commit -m "feat: per-asset standards-grounded health scoring in db layer"
```

---

## Task 7: UG.py — Criteria Reference panel + priority-ranked action plan

**Files:**
- Modify: `code/UG.py` (Health Index & Risk Assessment page — locate by searching for the existing `5x5 Risk Matrix` / `Weighted System Health Index` block)

- [ ] **Step 1: Locate the insertion point**

Run from `d:\Claude\UG`:
```
python -c "import io; [print(i+1, l.rstrip()) for i,l in enumerate(open('code/UG.py',encoding='utf-8')) if 'Risk Matrix' in l or 'Weighted System Health' in l or 'Recommended Action' in l]"
```
Note the line numbers of the Health Index page so the next edits land in the right block.

- [ ] **Step 2: Add the Criteria Reference expander**

In the Health Index & Risk Assessment page, immediately after the weighted-HI
metric is displayed, add a collapsible reference panel. Insert:

```python
    with st.expander("Criteria Reference (active thresholds & sources)"):
        import sys, os as _os
        sys.path.insert(0, _os.path.join(_os.path.dirname(__file__), "analysis"))
        import criteria as _crit
        for _param, _byclass in _crit.CRITERIA.items():
            for _vc, _spec in _byclass.items():
                _bands = ", ".join(f"{_v}->{_s}" for _v, _s in _spec["anchors"])
                st.caption(f"**{_param}** ({_vc}): {_bands}  \n_Source: {_spec['source']}_")
        st.caption("PD pattern factor: none x1.0, corona x0.9, surface x0.7, internal x0.4")
```

- [ ] **Step 3: Add priority-ranked action ordering**

Where the Recommended Action Plan / health table is built, compute a priority
rank per component so the highest-risk item sorts first. After the engine
result is available (the `scores`/`consequence` arrays already used on this
page), add:

```python
    import sys, os as _os2
    sys.path.insert(0, _os2.path.join(_os2.path.dirname(__file__), "analysis"))
    import health_index as _hix
    _priorities = [
        _hix.priority(_s, _c)
        for _s, _c in zip(scores, consequence)
    ]
    _order = sorted(range(len(scores)), key=lambda k: _priorities[k], reverse=True)
    st.caption("Maintenance priority (highest first): "
               + ", ".join(f"{health_items[k]} = {_priorities[k]:.0f}" for k in _order))
```

(`health_items`, `scores`, and `consequence` are the variable names already in
this page from the existing Health Index table; if they differ, match the
existing names found in Step 1.)

- [ ] **Step 4: Launch and verify**

Run from `d:\Claude\UG`:
```
python -m streamlit run code/UG.py
```
Open the Health Index & Risk Assessment page. Confirm:
- "Criteria Reference" expander lists every parameter with its bands and source.
- "Maintenance priority (highest first)" line appears and orders worst-health/highest-consequence items first.
- The weighted HI metric and 5x5 matrix still render.

- [ ] **Step 5: Commit** (skip if no git)

```bash
git add code/UG.py
git commit -m "feat: criteria reference panel and priority-ranked action plan"
```

---

## Task 8: Full integration test

**Files:** None (verification only)

- [ ] **Step 1: Run the full analysis test suite**

Run from `code/analysis`:
```
python -m pytest tests/ -v
```
Expected: all `test_criteria.py` and `test_health_index.py` tests PASS.

- [ ] **Step 2: Run the existing project tests (no regressions)**

Run from `code`:
```
python -m pytest tests/ -v
```
Expected: existing `test_db.py` / `test_zone_data.py` tests still PASS.

- [ ] **Step 3: End-to-end check with the sample data**

If MySQL is available, import `code/test_data.xlsx` via the Inspection Sheet
Upload, then open Health Index & Risk Assessment and confirm:
- Phase A (2015 cable, high IR, low PD) shows a higher Cable Health Index than
  Phase C (2009 cable, 380-620 MOhm, 42-88 pC).
- The Maintenance priority line ranks the Phase C / critical assets first.
- Changing the voltage class of an asset to HV lowers its PD scores at the same
  measured pC (HV thresholds are stricter).

- [ ] **Step 4: Update the version log**

Append a `v1.28` entry to `versions/VERSION_LOG.md` summarizing: new
`code/analysis/` engine (criteria.py + health_index.py), per-asset scoring in
`db.py`, criteria-reference panel + priority ranking in `UG.py`, criticality
columns added to `manholes`.

- [ ] **Step 5: Commit** (skip if no git)

```bash
git add versions/VERSION_LOG.md
git commit -m "docs: log v1.28 standards-grounded analysis engine"
```

---

## Notes for the implementer

- `criteria.py` and `health_index.py` must stay pure (no DB/Streamlit imports) — this is what keeps them testable and reusable for a future API.
- When a measured value is missing, scoring **falls back to the status label**, never crashes.
- PD pattern is not stored in the DB today, so DB-side PD scoring uses magnitude only (pattern factor still available in the engine for form/online use later).
- Do not change the return shape of `calculate_health_scores()` — `UG.py` and `get_latest_health_scores()` depend on `scores`/`likelihood`/`consequence`/`remarks`/`total`.
```
