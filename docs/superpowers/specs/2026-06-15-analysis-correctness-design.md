# Analysis-Correctness Design — Standards-Grounded Health Index Scoring

**Date:** 2026-06-15
**Project:** GPSC Underground Cable System — Testing, Diagnostic and Condition Assessment
**Scope of this spec:** Replace the ad-hoc Health Index / severity / risk logic with a standards-grounded, measurement-based scoring engine. Deployment and predictive (RUL/ML) work are explicitly deferred.

---

## 1. Background & Problem Statement

The existing Streamlit app (`code/UG.py` + `code/db.py`) computes a Health Index and risk
ranking, but the analysis is not defensible against IEEE/IEC/CIGRE practice. Confirmed defects:

| # | Problem | Location | Why it is wrong |
|---|---------|----------|-----------------|
| 1 | Health score discards measured numbers | `db.py` `STATUS_SCORE = {Normal:100, Monitor:60, Abnormal:20}` | 480 MΩ and 6,500 MΩ score identically; IEEE/CIGRE HI uses continuous scoring from measured values. |
| 2 | Severity thresholds not traceable to a standard | `UG.py` `_ir_score` / `_pd_score` (cutoffs 1000/10000 MΩ, 5/50 pC) | No citation; numbers look invented. |
| 3 | Tan δ collected but never scored | absent from `calculate_health_scores` | Tan δ (VLF) is the strongest XLPE aging indicator (IEEE 400.2-2013). |
| 4 | Consequence hardcoded `[3,4,4,5,3,2]` | `db.py` | Risk consequence must derive from asset criticality. |
| 5 | Scores aggregated at zone level, not per-asset | `calculate_health_scores` | Loses per-asset resolution; cannot rank individual assets. |
| 6 | Unit inconsistency: PD in mV (form) vs pC (DB/scoring) | form vs `pd_value` | Invalidates comparisons. |
| 7 | Aging is linear and ignores thermal loading | `db.py` aging block | Insulation aging is thermal (Arrhenius); linear is a rough proxy. |

**Decisions locked during brainstorming:**
- Voltage classes: **Mixed MV (22 kV) + HV (115 kV)** — thresholds selected per-asset by voltage class.
- Component model: **Hybrid** — keep the 6 visible components, map to IEEE sub-factors underneath.
- Scoring resolution: **continuous interpolation** within bands.
- Thresholds: the project assessment PDF contains **no GPSC-specific limits**, so standard-derived
  defaults (below) are authoritative.
- Database stays **MySQL** (brief mentions Postgres; not migrating in this scope).

---

## 2. Architecture

All scoring lives in new, pure (no DB, no Streamlit) modules so it is unit-testable and reusable.

```
code/analysis/
  criteria.py            # severity-criteria tables (data only, with standard citations)
  health_index.py        # pure scoring functions
  CRITERIA.md            # human-readable criteria reference with citations
  tests/
    test_criteria.py
    test_health_index.py
```

`code/db.py` becomes a thin caller; `code/UG.py` is structurally unchanged and only receives
correct numbers (plus two small display additions).

**Data flow (per asset, per inspection):**

```
raw measurements (IR MΩ, PD pC, Tanδ %, ΔT °C, sheath A, visual) + voltage_class + criticality fields
   → criteria.py (bands per parameter per voltage class)
   → health_index.score_measurement()  -> 0–100 condition score per sub-factor
   → health_index.component_hi()        -> 6 component scores
   → health_index.overall_hi()          -> weighted 0–100 + health band
   → health_index.criticality()         -> consequence 1–5
   → health_index.risk()/priority()     -> likelihood, consequence, risk level, priority rank
```

**Rules:**
- `criteria.py` and `health_index.py` import nothing from DB or Streamlit.
- Voltage class selects the threshold column; missing class defaults to MV.
- Back-compatible: records with only a status label (no numeric value) fall back to label-based
  scores (Normal=100, Monitor=60, Abnormal=20).

---

## 3. Severity Criteria (continuous; anchor points per voltage class)

Each parameter maps a measured value to a 0–100 condition score by **piecewise-linear
interpolation** between anchor points. Anchor scores: No-Action=100, Further-Study/Monitor=60,
Action=20 (interpolated between).

### 3.1 Tan δ — VLF dissipation factor (IEEE 400.2-2013 Table 2, PE/XLPE, 0.1 Hz; ×10⁻³)
Same for MV & HV (normalized at U₀). Condition score = **min** of the three sub-metrics.

| Sub-metric | No Action (100) | Further Study (60) | Action (20) |
|---|---|---|---|
| Mean Tan δ @ U₀ | < 4 | 4 – 50 | > 50 |
| Tip-up Δ(1.5U₀ − 0.5U₀) | < 5 | 5 – 80 | > 80 |
| Temporal stability (σ) | < 0.1 | 0.1 – 0.5 | > 0.5 |

### 3.2 PD — partial discharge (IEEE 400.3-2006, IEC 60270, IEC 60840 HV, IEC 60502-2 MV, CIGRE TB 815)
Magnitude band × pattern-severity factor.

| | Good (100) | Monitor (60) | Action (20) |
|---|---|---|---|
| MV 22 kV magnitude | < 5 pC | 5 – 100 pC | > 100 pC |
| HV 115 kV magnitude | < 5 pC | 5 – 50 pC | > 50 pC |
| Pattern factor (multiplier on score) | None ×1.0 | Corona ×0.9 · Surface ×0.7 | Internal ×0.4 |

### 3.3 Insulation resistance, DC (IEEE 400-2012, IEEE 43 PI/DAR) — supplementary, low weight
| | Good (100) | Monitor (60) | Action (20) |
|---|---|---|---|
| IR magnitude (MV & HV) | > 10 GΩ | 1 – 10 GΩ | < 1 GΩ |
| Polarization Index (optional) | ≥ 2.0 | 1.0 – 2.0 | < 1.0 |
| DAR (optional) | ≥ 1.25 | 1.0 – 1.25 | < 1.0 |

### 3.4 IR thermography ΔT (NETA MTS-2019 Table 100.18)
| ΔT vs reference | Score |
|---|---|
| < 1 °C | 100 |
| 1 – 3 °C | 80 |
| 4 – 15 °C | 50 |
| > 15 °C | 20 |

### 3.5 Sheath / bonding current (IEEE 575-2014, CIGRE TB 283/797) — sheath-to-load ratio
| Sheath / load current | Score |
|---|---|
| < 10 % | 100 |
| 10 – 20 % | 60 |
| > 20 % | 20 |

### 3.6 Visual / jacket — qualitative
Normal = 100, Monitor = 60, Abnormal = 20 (documented).

---

## 4. Component Roll-up (hybrid model)

`component_HI = Σ(wᵢ·sᵢ) / Σ(wᵢ·100) · 100` where `sᵢ` = sub-factor score (0–100).

| Visible component | Sub-factors (internal) | Sub-weights |
|---|---|---|
| Cable Health | Tan δ · PD · IR · jacket visual · IR-thermo ΔT | 30 / 30 / 10 / 15 / 15 |
| Joint Health | PD(joint) · IR-thermo ΔT(joint) · joint visual | 35 / 30 / 35 |
| Feeder/Bonding | sheath-current ratio · link-box · load balance | 50 / 30 / 20 |
| Manhole/Vault | overall visual · water/flood · structural | 60 / 40 (where data exists) |
| Aging | thermal-age model (§4.1) | — |
| Spare Parts | manual input (no DB data) | — |

### 4.1 Aging model
`aging_score = max(0, (1 − age / design_life) · 100)`
`design_life` = 30 yr (MV) / 40 yr (HV) per IEC 60502 / 60840 service expectation.
Arrhenius thermal de-rating is a documented **stub** for the later predictive phase.

### 4.2 Overall HI and health bands
Overall HI = weighted sum of the 6 components using existing **Standard** (equal) or **Expert**
weights (UI already present).

| HI | Grade | Action |
|---|---|---|
| 85–100 | Very Good | Normal operation |
| 70–85 | Good | Routine monitoring |
| 50–70 | Fair | Increased monitoring / plan |
| 30–50 | Poor | Schedule intervention |
| 0–30 | Very Poor | Urgent action |

---

## 5. Criticality → Consequence → Risk

### 5.1 Likelihood (1–5) from condition
| Component HI | Likelihood |
|---|---|
| ≥ 80 | 1 |
| 65–80 | 2 |
| 50–65 | 3 |
| 35–50 | 4 |
| < 35 | 5 |

### 5.2 Consequence (1–5) from asset criticality
`criticality = 0.5·voltage_factor + 0.3·redundancy_factor + 0.2·load_factor`, then bucketed 1–5.

| Factor | 1 (low) | 3 (med) | 5 (high) |
|---|---|---|---|
| Voltage class | — | MV 22 kV | HV 115 kV |
| Redundancy | n-1 / meshed | partial backup | radial / no backup |
| Load served | < 33 % cap | 33–66 % | > 66 % cap |

Defaults when data missing: voltage by class (MV→3, HV→5); redundancy 3; load 3.

### 5.3 Risk & priority
- Risk = Likelihood × Consequence, plotted on the existing 5×5 matrix (UI unchanged).
- Risk level: Low / Medium / High / Critical (existing matrix mapping).
- **Maintenance priority** `priority = (100 − overall_HI) × consequence`; higher = fix first.
  Drives the Recommended Action Plan ranking (replaces static text).

---

## 6. Integration & UI

- `criteria.py`: Section 3 tables keyed `parameter → voltage_class → bands[]`, each band with a
  `source` citation string.
- `health_index.py`: `score_measurement`, `component_hi`, `overall_hi`, `criticality`, `risk`,
  `priority`, `health_band`.
- `db.py`: rewrite `calculate_health_scores()` to score per-asset via `health_index`, then
  aggregate to zone/feeder. Delete `STATUS_SCORE` and the hardcoded consequence array. Keep label
  fallback for legacy records.
- `db.py` schema: add `voltage_class VARCHAR(10)`, `redundancy VARCHAR(20)`, `load_factor FLOAT`
  to `manholes` (ALTER-TABLE migrations with safe defaults).
- `UG.py`: unchanged structure; add (a) collapsible **Criteria Reference** panel (active thresholds
  + citations), (b) priority-ranked action plan. The 6-component table, weight buttons, gauge, and
  risk matrix now receive correct numbers.

---

## 7. Testing (TDD)

- `test_criteria.py`: bands well-formed, monotonic, no gaps; every band has a `source`.
- `test_health_index.py`: known-input/known-output checks encoding the standards, e.g.:
  - IR 480 MΩ scores lower than 6,500 MΩ.
  - Internal PD scores worse than corona PD at equal magnitude.
  - Tan δ mean 60×10⁻³ → Action band (≤ 20-ish).
  - HV-radial asset has higher consequence than MV-meshed.
  - Legacy record with only a status label falls back to label score.

---

## 8. Out of Scope (this round)

- RUL / remaining-life forecasting, ANN/ML prediction, online PD streaming (later predictive phase).
- Postgres migration (staying on MySQL).
- Auth / multi-user.
- Arrhenius thermal de-rating (documented stub only).
- Web deployment (Streamlit Cloud / Docker) — specced separately after analysis is correct.

---

## 9. References

- IEEE 400-2012; IEEE 400.2-2013 (VLF, Tan δ); IEEE 400.3-2006 (field PD); IEEE 43 (PI/DAR);
  IEEE 575-2014 (sheath bonding).
- IEC 60270 (PD measurement); IEC 60502-2 (MV cables); IEC 60840 (HV cables 30–150 kV);
  IEC 60505 (insulation aging).
- NETA MTS-2019 Table 100.18 (thermography ΔT).
- CIGRE TB 283 / 797 (sheath bonding); CIGRE TB 815 (service experience); CIGRE asset-HI methodology.
