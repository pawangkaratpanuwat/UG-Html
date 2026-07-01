# Realistic Full-System Test Data — Design

**Date:** 2026-06-15
**Project:** GPSC Underground Cable System
**Scope:** Build a paper-grounded, multi-date, MV+HV test dataset that exercises the whole system (inspection → mapping → health index → risk → overview/trends), and wire the few remaining seams so the new analysis engine scores it correctly.

---

## 1. Goal & Decisions

Produce `code/test_data.xlsx` covering the full system for testing and visualization, with values grounded in real practice (IEEE/IEC/CIGRE). Locked decisions:
- **Coverage:** representative MV+HV set — keep real F0658 (HV) + add feeders incl. 22 kV MV, ~5 zones, full condition spectrum.
- **Time:** multi-date, 3 cycles (2021 / 2023 / 2025) showing degradation.
- **Engine:** wire it fully — populate and persist `voltage_class / redundancy / load_factor` so criticality-based risk varies per asset.

---

## 2. Dataset

~5 feeders, 5 zones, MV+HV, 3 inspection cycles:

| Feeder | Zone | Class | MH | Install | Condition arc |
|---|---|---|---|---|---|
| F0658 | 2 | HV 115 kV | 18 | 2009–15 | A good; B joint-PD degrading; C water-tree → critical by 2025 |
| F0421 | 1 | HV 115 kV | 8 | 2018 | New, Very Good throughout (baseline) |
| F0825 | 3 | HV 115 kV | 8 | 2016 | Mid-age, Good→Fair, one joint warning |
| F22-A | 8 | MV 22 kV | 10 | 2008 | Old MV; thermal aging + MV-class PD rising to Action |
| F22-B | 5 | MV 22 kV | 8 | 2019 | Newer MV, Good with one Monitor |

### Degradation physics (grounded)
- **Water-tree breakthrough (CIGRE TB 815/841):** F0658-C critical sections IR 16,500 → 6,500 → 480 MΩ; PD 8 → 45 → 88 pC; Tan δ 0.3 → 0.9 → 2.5 % across 2021/23/25.
- **IEC 60885-3 early warning:** PD crosses Monitor one cycle before IR drops (F0658-B joints).
- **Thermal aging (Arrhenius, IEC 60505):** MV F22-A Tan δ/PD creep up with age/load.
- **Bonding faults (IEEE 575):** a few sheath-current Monitors on aged sections.

### Criticality (drives risk-matrix spread)
| Feeder | voltage_class | redundancy | load_factor | ≈ consequence |
|---|---|---|---|---|
| F0658 | HV | radial | 0.8 | 5 |
| F0421 | HV | meshed | 0.4 | 3 |
| F0825 | HV | partial | 0.5 | 3 |
| F22-A | MV | radial | 0.7 | 3–4 |
| F22-B | MV | partial | 0.3 | 2 |

Outcome: full health spectrum (Very Good → Very Poor); risk matrix populated across all 4 levels; MV and HV scored on their own thresholds.

---

## 3. Wiring changes

### 3.1 Tan δ unit fix (`code/analysis/criteria.py`)
Data stores Tan δ in **percent**; criteria anchors were in ×10⁻³, so %-valued data clamped to 100 (mis-scored). Change anchors to percent per IEEE 400.2-2013 Table 2:
`tan_delta.both.anchors = [(0.4, 100), (5, 60), (10, 20)]`, source string updated to note "%".
Update `code/analysis/CRITERIA.md` and the Tan δ tests accordingly:
- `test_criteria` (unchanged structurally; anchors still ascending/unique).
- `test_health_index`: replace `test_tan_delta_high_is_action` to assert `score_measurement("tan_delta", 6.0) <= 20` and add `score_measurement("tan_delta", 0.1) == 100`.

### 3.2 Multi-date save (`code/db.py` `save_inspection`)
Change the existence check from `WHERE manhole_name=%s` to `WHERE manhole_name=%s AND inspect_date=%s` (same manhole+date updates; new date inserts). All other logic unchanged. This makes the existing `uq_manhole_date` key meaningful and lets the 3 cycles coexist. Rows are imported oldest→newest so the Overview's `MAX(id)` latest-row logic still selects the newest date.

### 3.3 Criticality persistence (`code/db.py` + `code/UG.py`)
- `db.save_inspection`: the `manholes` `INSERT ... ON DUPLICATE KEY UPDATE` also writes `voltage_class`, `redundancy`, `load_factor` from the record (COALESCE so missing values don't overwrite existing).
- `code/UG.py` import `col_map`: add `"Voltage Class": "voltage_class"`, `"Redundancy": "redundancy"`, `"Load Factor": "load_factor"`; add `load_factor` to the float-coercion loop.

### 3.4 Generator (`code/generate_test_data.py`)
Full rewrite. New HEADERS columns: `Voltage Class`, `Redundancy`, `Load Factor`. Per-feeder config (info, GPS, suffixes, joints, criticality) × per-date status/measurement tables. `build_rows()` loops feeders × the 3 dates (oldest first). Realistic numeric ranges per §2. Excel sheets: **Inspections** (importable), **Expected Results**, **Data Summary**. Docstring cites the standards/papers used.

---

## 4. Verification

1. `python code/generate_test_data.py` → `code/test_data.xlsx` exists, ≈156 rows (5 feeders × MH × 3 dates), 3 sheets.
2. `cd code/analysis && python -m pytest tests/ -q` → all green after Tan δ fix.
3. `cd code && python -m pytest tests/ -q` → no regressions.
4. Import via the app (Inspection Sheet → Upload Excel → Import to MySQL), then:
   - `db.calculate_health_scores()` returns component scores spanning bands (not all ~90+).
   - Health Index page risk cells populate across Low/Medium/High/Critical.
   - Overview trend charts show 2021→2025 decline for F0658-C.
   - MV asset (F22-A) at a given pC scores worse than the same pC on an HV asset only where HV thresholds are stricter — confirm MV vs HV scoring differs.

---

## 5. Out of scope
- No new UI pages; Overview/trend rendering already exists.
- No RUL/forecast model (separate phase).
- No change to the per-phase mV PD table semantics (engine uses `pd_value` pC).
