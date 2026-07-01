# UG.py Improvements Design
**Date:** 2026-06-10  
**Project:** GPSC Underground Cable System — Testing, Diagnostic and Condition Assessment  

---

## Overview

Enhance the existing 3-tab Streamlit app (`code/UG.py`) to support real database persistence (MySQL), zone-based GPS mapping matching the CC-03 cable network drawings (9 zones), and a weighted Health Index calculator.

---

## Architecture

| File | Purpose |
|---|---|
| `code/UG.py` | Main Streamlit app — all 3 tabs |
| `code/db.py` | MySQL connection helper + all CRUD queries |
| `code/zone_data.py` | Static lookup of Zone 1–9 manhole names from CC-03 |
| `.env` | MySQL credentials (host, user, password, database name) |
| `requirements.txt` | Updated with `mysql-connector-python`, `python-dotenv` |

The app reads MySQL credentials from `.env`. Required variables: `DB_HOST`, `DB_PORT` (default 3306), `DB_USER`, `DB_PASSWORD`, `DB_NAME`. If the DB is unreachable, it falls back to in-memory session state so the app still works offline without error.

---

## MySQL Schema

### Table: `inspections`
Stores one row per inspection form submission.

| Column | Type | Notes |
|---|---|---|
| id | INT AUTO_INCREMENT PK | |
| zone | VARCHAR(10) | Zone 1–9 |
| manhole_name | VARCHAR(100) | |
| inspect_date | DATE | |
| cable_code | VARCHAR(100) | |
| cable_type | VARCHAR(100) | |
| cable_mfg | VARCHAR(100) | |
| cross_section | FLOAT | mm² |
| mfg_year | VARCHAR(10) | |
| ambient_temp | FLOAT | °C |
| humidity | FLOAT | % |
| joint_type | VARCHAR(100) | |
| link_box_status | VARCHAR(20) | Normal/Monitor/Abnormal |
| visual_jacket_a | VARCHAR(20) | Normal/Monitor/Abnormal |
| visual_jacket_b | VARCHAR(20) | |
| visual_jacket_c | VARCHAR(20) | |
| ir_status | VARCHAR(20) | |
| pd_status | VARCHAR(20) | |
| current_status | VARCHAR(20) | |
| overall_status | VARCHAR(20) | Computed at save time: worst of visual/IR/PD/current/link_box statuses (Abnormal > Monitor > Normal) |
| created_at | TIMESTAMP | |

### Table: `manholes`
GPS coordinates and current condition per manhole.

| Column | Type | Notes |
|---|---|---|
| id | INT AUTO_INCREMENT PK | |
| name | VARCHAR(100) | e.g. MH-01 |
| zone | VARCHAR(10) | Zone 1–9 |
| latitude | DOUBLE | |
| longitude | DOUBLE | |
| status | VARCHAR(20) | Normal/Monitor/Abnormal |
| last_inspected | DATE | |
| health_score | FLOAT | 0–100% |

### Table: `health_scores`
One row per manhole per assessment.

| Column | Type | Notes |
|---|---|---|
| id | INT AUTO_INCREMENT PK | |
| manhole_name | VARCHAR(100) | |
| zone | VARCHAR(10) | |
| assessed_date | DATE | |
| score_aging | FLOAT | 0–100 |
| score_feeder | FLOAT | |
| score_cable | FLOAT | |
| score_joint | FLOAT | |
| score_manhole | FLOAT | |
| score_spare | FLOAT | |
| likelihood | INT | 1–5 |
| consequence | INT | 1–5 |
| weight_mode | VARCHAR(20) | standard / expert |
| weighted_hi | FLOAT | final weighted score |

---

## Tab 1 — Underground Cable Inspection Sheet

**Changes from current:**
- Add **Zone** selector (Zone 1–9) to General Information section
- Save button calls `db.save_inspection()` — inserts full record to `inspections` table
- Add **Load Past Record** expander at the top: dropdown lists saved inspections by `zone + manhole + date`; selecting one populates the entire form

**No other structural changes** — all existing sections (visual inspection, current measuring, IR, PD, responsibility) remain as-is.

---

## Tab 2 — GPS Map + Zone Overview

**Changes from current:**

### Zone Filter
Dropdown at top: "All Zones" or Zone 1 through Zone 9. Filters both the table and the map.

### Pre-loaded Manhole Data
`zone_data.py` contains the manhole names and zone assignments extracted from CC-03 sheets. These are the default rows when no DB data exists. GPS coordinates default to 0,0 until the user fills them in.

**Zone 1–9 manhole list (from CC-03):**
- Zone 1: GLOW ENERGY substations and MH nodes along ZONE 1 route
- Zone 2: GLOW ENERGY-CLAF1/2, MH nodes, OCS4 substation
- Zone 3: GPSC CUP substations, THASCO, MH-3 series nodes
- Zone 4: KURARAY, ZEON, NCT, ENVICCO substations, MH-4 series
- Zone 5: GLOW ENERGY-RC1, GPPP263-MCC2, MH-24/25 series
- Zone 6: GLOW ENERGY-RC1, GPPP263-MCC2, MH-26 series
- Zone 7: ATCM2, RY2, CUP2, MCC substation, MH-3x series
- Zone 8: GPPP2&GPPP3 substation, MH-30 series (22kV only)
- Zone 9: GPSC CUP1, RMU, GCC, THASCO, BIG, S&L substations, MH-4x/5x series

### Pin Colors
- Blue = Normal
- Orange = Monitor  
- Red = Abnormal

### Hover Tooltip (popup)
Each pin popup shows:
- Manhole name + Zone
- Status (color-coded badge)
- Last inspection date
- Health Index score (%)

### Cable Route Lines
PolyLine per zone drawn in the zone's status color (worst status among manholes in that zone).

### Data Source
Load from `manholes` table if DB connected; otherwise use `zone_data.py` defaults merged with any edits made in the session table editor.

---

## Tab 3 — Health Index & Risk Assessment

**Changes from current:**

### Weight Buttons
Two buttons at the top of the scoring section:

**Standard Weights** (equal):
- All 6 sub-items: 16.67% each

**Expert Weights** (engineering-tuned for underground cables):
| Sub-Item | Weight |
|---|---|
| Cable Health Index | 25% |
| Joint Health Index | 20% |
| Feeder Health Index | 20% |
| Health Index based on Aging | 15% |
| Manhole Health Index | 12% |
| Spare Part Availability Index | 8% |

Clicking either button fills a new **Weight (%)** column in the scoring table. The user can still edit weights manually. A live total shows the sum (must equal 100%).

### Weighted Health Index Calculation
`Weighted HI = Σ (Condition Score × Weight / 100)`

Replaces the current simple average. Displayed as the main metric at the bottom.

### Zone Selector
Filter the health scores table to a specific zone.

### Risk Matrix
Unchanged — 5×5 HTML matrix plots all sub-items by Likelihood × Consequence.

---

## Error Handling

- DB connection failure: show a yellow warning banner, continue with session state
- Missing GPS coordinates: skip that pin on the map (don't crash)
- Weights not summing to 100%: show red warning, disable Save until fixed

---

## Out of Scope

- User authentication / login
- Export to PDF or Excel
- Real-time multi-user sync
- Historical trend charts
