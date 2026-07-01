# GPSC Underground Cable System

![GPSC Underground Cable System — Overview dashboard](docs/screenshots/overview.png)

Condition-monitoring and asset-management web app for GPSC's underground cable feeder
network. It turns field inspection data into Health Index scores, risk ratings, maps, and
remaining-life predictions. Built with **Streamlit** and **MySQL or PostgreSQL**.

> The app runs with **no database** too — every page falls back to demo data, so you can try
> it immediately.

## Contents

1. [What it does](#1-what-it-does)
2. [Quick start (run locally)](#2-quick-start-run-locally)
3. [Deployment (Aiven + Streamlit Cloud)](#3-deployment-aiven--streamlit-cloud)
4. [How it works (the scoring)](#4-how-it-works-the-scoring)
5. [Database](#5-database)
6. [Project structure & code](#6-project-structure--code)
7. [Tests](#7-tests)

---

## 1. What it does

Pages are selected from the sidebar (`page = st.radio(...)` in `code/UG.py`):

| Page | Purpose |
|---|---|
| **Overview** | Dashboard — KPIs, Route Health gauge, risk matrix, per-phase risk, test-trend charts, route map, soonest end-of-life strip |
| **Inspection Sheet** | Data entry, in two sub-tabs: **⚡ Electrical Inspection** (measurements) and **📋 Manhole Visual Sheet** (the GPSC paper form — room / structure / duct / grounding / responsibility) |
| **Edit Data** | View, edit, delete inspection records & manhole assets · CSV export · delete confirmation · health-score recalc |
| **Manhole GPS Mapping** | Folium map of all manholes with status markers; the route line follows manhole sequence |
| **Network Topology** | Single-line cable route diagram between substations |
| **Health Index & Risk Assessment** | Per-asset HI breakdown, 5×5 risk matrix (click a cell for the manholes in it), maintenance priority, predicted remaining life |
| **3D Route (Sandbox)** | Experimental pydeck map — each manhole as a **3D column** (height & color = condition); tilt to view. Optional `MAPBOX_API_KEY` for a Mapbox basemap |

### Screenshots

| Health Index & Risk Assessment | Manhole GPS Mapping |
|---|---|
| ![Health Index page](docs/screenshots/health-index.png) | ![GPS Mapping page](docs/screenshots/gps-mapping.png) |
| **Inspection Sheet** | |
| ![Inspection Sheet](docs/screenshots/inspection-sheet.png) | |

---

## 2. Quick start (run locally)

**Prerequisites:** Python 3.12 (recommended). No database needed to try it.

A `Makefile` wraps everything in a local `.venv` (run `make` to list targets):

```bash
make install   # create .venv and install pinned dependencies
make run       # launch the app at http://localhost:8501
```

That's it — without a database, every page shows demo data from `zone_data.py`.

Other targets:

```bash
make seed      # generate code/test_data.xlsx sample data (import via Inspection Sheet)
make test      # run all test suites
make env       # create code/.env from the template
make clean     # remove the venv and caches
```

### Use a real database (optional)

```bash
make env       # creates code/.env from code/.env.example
# edit code/.env → set DB_ENGINE + DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME
```

Tables are **created automatically** on first connection (`db.create_tables()`), so an empty
database is fine. See [§5 Database](#5-database) for the MySQL/PostgreSQL switch.

### Without Make

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r code/requirements.txt
streamlit run code/UG.py
cd code && python -m pytest tests/ analysis/tests/ -v   # tests
```

---

## 3. Deployment (Aiven + Streamlit Cloud)

The app deploys on **Streamlit Community Cloud** from the `master` branch (main file
`code/UG.py`), backed by a managed **Aiven** database. Pushing to `master` auto-redeploys.

```
GitHub repo ──► Streamlit Community Cloud (runs code/UG.py)
                      │  reads DB creds from Secrets
                      ▼
                Aiven (MySQL or PostgreSQL, SSL)
```

### Step 1 — Create the database on Aiven

1. Sign up at **[aiven.io](https://aiven.io)** → **Create service** → choose **MySQL** *or*
   **PostgreSQL** (the app supports both), a region, and a plan (free tier is fine).
2. When the service is **Running**, open its **Connection information** and map the fields:

   | Aiven field | App key |
   |---|---|
   | Host | `DB_HOST` |
   | Port (a random high port — **not** 3306/5432) | `DB_PORT` |
   | User (`avnadmin`) | `DB_USER` |
   | Password (click 👁 to reveal) | `DB_PASSWORD` |
   | Database (`defaultdb`) | `DB_NAME` |
   | SSL mode (`require`) | `DB_SSLMODE` *(PostgreSQL only)* |

   > ⚠️ **Aiven enforces SSL.** MySQL: auto-enabled when the host contains `aivencloud`.
   > PostgreSQL: set `DB_SSLMODE=require`.

3. No manual schema step — the app creates its tables on first connect. Load data via the
   **Inspection Sheet** page or an Excel import.

### Step 2 — Deploy on Streamlit Community Cloud

1. Push the repo to GitHub.
2. **[share.streamlit.io](https://share.streamlit.io)** → **Create app** → from GitHub.
3. Set **Repository**, **Branch = `master`**, **Main file = `code/UG.py`**.
4. **Advanced settings → Python version = 3.12** (see the note below).
5. Add **Secrets** (next step) → **Deploy**.

### Step 3 — Put the Aiven credentials in Secrets

**Manage app → ⚙ Settings → Secrets**, paste a TOML block. Changes take ~1 min; **Reboot**
if needed.

```toml
# MySQL service
DB_ENGINE = "mysql"
DB_HOST   = "mysql-xxxx-yourname.aivencloud.com"
DB_PORT   = "21943"
DB_USER   = "avnadmin"
DB_PASSWORD = "<your-aiven-password>"
DB_NAME   = "defaultdb"
```

```toml
# PostgreSQL service
DB_ENGINE = "postgres"
DB_HOST   = "pg-xxxx-yourname.aivencloud.com"
DB_PORT   = "21943"
DB_USER   = "avnadmin"
DB_PASSWORD = "<your-aiven-password>"
DB_NAME   = "defaultdb"
DB_SSLMODE = "require"
```

Switching engines is just changing `DB_ENGINE` (and host/port/SSL to match the other
service). The two services hold **separate data** — switching doesn't migrate rows.

### Operating notes

- **Python version:** pin **3.12**. Streamlit Cloud otherwise picks the newest interpreter
  (e.g. 3.14), where compiled deps (pandas/numpy/pyarrow) may lack wheels → a native crash
  at startup (`free(): invalid next size … Aborted` / "Oh no. Error running app."). It does
  **not** read `runtime.txt`; set it in the UI.
- **Dependencies:** pinned in `code/requirements.txt` for reproducible builds.
- **Redeploy:** push to `master`; if it doesn't refresh, **Manage app → Reboot**. On a crash,
  check **Manage app → logs** — a Python traceback = app bug; a native `Aborted`/`free()` =
  Python-version/dependency mismatch.

---

## 4. How it works (the scoring)

The scoring engine (`code/analysis/health_index.py`) is pure Python — no DB, no Streamlit —
so it's unit-tested in isolation. All thresholds live in `code/analysis/criteria.py`.

### Health Index (condition, 0–100)

`100 = perfect, 0 = failed.` Computed in three steps.

**Step 1 — score each measurement.** Numeric values are interpolated against
standards-based anchor points; qualitative labels map to fixed scores
(`Normal=100, Monitor=60, Abnormal=20`).

| Parameter | Unit | Basis | Anchors (value → score) |
|---|---|---|---|
| `tan_delta` | % | **IEEE 400.2-2013 Table 2** (PE/XLPE, 0.1 Hz VLF) | 0.4→100, 5→60, 10→20 |
| `pd` (MV) | pC | Heuristic — IEC 60502-2 / CIGRE TB 815 (field pC not codified) | 5→100, 100→60, 200→20 |
| `pd` (HV) | pC | Heuristic — IEC 60840 / CIGRE TB 815 | 5→100, 50→60, 100→20 |
| `ir` | MΩ | Heuristic (DC IR; not temp/length-normalized) | 1000→20, 5500→60, 10000→100 |
| `thermo_dt` | °C ΔT | **NETA MTS-2019 Table 100.18** | 1→100, 3→80, 15→50, 30→20 |
| `sheath_ratio` | % of load | IEEE 575-2014 / CIGRE TB 283 | 10→100, 20→60, 40→20 |

Interpolation is piecewise-linear (clamped past the end anchors). PD magnitude is then
scaled by a **pattern multiplier**: none 1.0 · corona 0.9 · surface 0.7 · internal 0.4.
**Missing measurements are excluded** from the average (the engine renormalizes), so a
missing reading neither inflates nor penalizes the score.

**Step 2 — component HI** = weighted average of the sub-factor scores
(`db.update_manhole_health_scores()`):

| Sub-factor | Weight | | Sub-factor | Weight |
|---|---|---|---|---|
| Partial Discharge | 30 | | Visual (jacket) | 10 |
| Tan Delta | 25 | | Shield/bonding current | 5 |
| Insulation Resistance | 15 | | Link Box | 5 |
| IR Thermography (ΔT) | 10 | | **Total** | **100** |

**Step 3 — Route HI** = `mean(health_score of all manholes)`. Shown on the Overview gauge
and as the Health Index page headline (same value, so the pages agree). Bands:
**≥80 GOOD · ≥50 MONITOR · <50 CRITICAL**.

> The Health Index page's 6-component table (Aging, Feeder, Cable, Joint, Manhole, Spare) is
> a separate **risk/diagnostic** breakdown — it adds asset-management dimensions (aging,
> spares) not in the condition formula, so it isn't expected to equal the headline.

### Risk assessment (5×5 matrix)

Per **manhole**: `Likelihood (from HI) × Consequence (from criticality) → risk level`.
Both the Overview and Health Index matrices use this same per-manhole basis.

- **Likelihood** from HI: ≥80→1, ≥65→2, ≥50→3, ≥35→4, <35→5.
- **Consequence** = `round(0.5·voltage + 0.3·redundancy + 0.2·load)` — voltage HV=5/MV=3;
  redundancy meshed·n-1=1 / partial=3 / radial·none=5; load >0.66→5 / ≥0.33→3 / else 1.
- **Maintenance priority** = `(100 − HI) × Consequence` (higher = fix first).

Per **phase** (Overview): risk level from the phase's defect presence, reliability from
`% Normal` (≥75 HIGH / ≥50 MEDIUM / else LOW), risk score = `100 − avg phase HI`.

### Phase trend (↑ / ↓ / →)

Compares the **weighted defect rate** between the two most recent inspection dates per phase
(`db.get_phase_trend()`): `rate = (n_abnormal + 0.5·n_monitor) / n_total`. A change of
>10 percentage points flags improving (↑) or deteriorating (↓); otherwise stable (→).

### Predicted remaining life

For each manhole with ≥2 inspection dates, the engine recomputes HI at every inspection,
fits a least-squares trend (HI points/year), and projects when HI reaches the end-of-life
floor (**HI = 30**): `remaining_years = (current_HI − 30) / decline_rate`. Outlook labels:
Critical (<1 yr) · Monitor (1–3 yr) · Healthy (>3 yr) · Stable/improving · Past end of life.

Each forecast carries a **confidence** from sample size and fit (R²): 2 points → Low,
≥4 points & R²≥0.75 → High, R²≥0.4 → Medium, else Low. The soonest predicted failure is
surfaced on the Overview dashboard.

---

## 5. Database

Three tables, **auto-created on first connection** (`db.create_tables()`). `manholes` is the
asset master; `inspections` and `manhole_visual` each hold many dated records per manhole.

```
                      ┌──────────────────────────┐
                      │         manholes         │   1 row per manhole (asset master)
                      │  name (unique) · zone    │
                      │  health_score · status   │
                      └─────────────┬────────────┘
                        manhole_name │ (1 ── many)
                ┌────────────────────┴────────────────────┐
                ▼                                          ▼
    ┌───────────────────────┐                 ┌───────────────────────────┐
    │      inspections       │                 │      manhole_visual        │
    │  electrical readings   │                 │  GPSC paper visual sheet   │
    │  1 row / manhole / date│                 │  1 row / manhole / visit   │
    └───────────────────────┘                 └───────────────────────────┘
```

### Pick the engine — MySQL or PostgreSQL

One env var switches the whole data layer (default **MySQL**, so existing deploys are
unchanged):

| | MySQL (default) | PostgreSQL |
|---|---|---|
| `DB_ENGINE` | `mysql` | `postgres` |
| Typical port | 3306 | 5432 (Aiven: random) |
| SSL | auto for Aiven hosts | set `DB_SSLMODE=require` |
| Driver | `mysql-connector-python` | `psycopg2-binary` |

Queries are written **once in MySQL dialect**; when `DB_ENGINE=postgres`, `db._translate()`
rewrites each statement on the fly:

| MySQL | → PostgreSQL |
|---|---|
| `` `col` `` (backticks) | `"col"` |
| `IFNULL(…)` | `COALESCE(…)` |
| `INT AUTO_INCREMENT` | `SERIAL` |
| `TINYINT` / `DOUBLE` | `SMALLINT` / `DOUBLE PRECISION` |
| `MODIFY COLUMN` | `ALTER COLUMN` |
| `ADD UNIQUE KEY` | `ADD CONSTRAINT … UNIQUE` |
| `ON DUPLICATE KEY UPDATE` | `ON CONFLICT … DO UPDATE` |

Connection, cursor, liveness-ping and autocommit are dispatched per engine, and a
case-insensitive row wrapper keeps `row["Name"]` working under Postgres alias folding.

### Tables

**`inspections`** — electrical readings, one row per manhole per date *(unique:
`manhole_name + inspect_date`)*

| Column(s) | Description |
|---|---|
| `manhole_name`, `inspect_date` | Which manhole, which visit |
| `ir_status_*`, `pd_status_*`, `current_*` | Per-phase status `a/b/c` (`Normal`/`Monitor`/`Abnormal`) |
| `visual_jacket_*`, `visual_joint_*`, `link_box_*` | Per-phase visual/link-box status |
| `ir_value` · `pd_value` · `tan_delta` | Measurements: MΩ · pC · % |

**`manholes`** — asset master, one row per manhole *(unique: `name`)*

| Column(s) | Description |
|---|---|
| `name`, `zone`, `phase`, `feeder_name` | Identity & location |
| `health_score`, `status` | Latest computed HI (0–100) & worst status |
| `voltage_class`, `redundancy`, `load_factor`, `has_joint` | Criticality inputs |

**`manhole_visual`** — GPSC visual paper sheet, one row per manhole per visit *(unique:
`manhole_name + inspect_date`)*

| Column(s) | Description |
|---|---|
| header fields | `manhole_type`, `cable_feeder_no`, `gps_mark`, `location` |
| `room_json`, `structure_json` | Manhole-room & cable-support conditions |
| `power_duct_json`, `control_duct_json` | Duct counts (Total/Used/Spare) |
| grounding + `resp_json` | Grounding readings & sign-off (Inspected/Witnessed/Reviewed) |

---

## 6. Project structure & code

```
.
├── README.md · Makefile · .streamlit/        # docs, dev helpers, Streamlit config
├── code/                                      # ── application source ──
│   ├── UG.py                  # the whole Streamlit UI (all pages)
│   ├── db.py                  # data layer (MySQL/PostgreSQL)
│   ├── zone_data.py           # static zones/feeders (demo fallback)
│   ├── generate_test_data.py  # sample-data generator
│   ├── requirements.txt · .env.example
│   ├── analysis/              # pure scoring engine (no DB/Streamlit)
│   │   ├── health_index.py    # HI + risk + forecast math
│   │   ├── criteria.py        # IEEE/IEC threshold tables
│   │   └── tests/
│   └── tests/
├── assets/      icons/ + CC-03_Edit.pdf (cable drawing)
├── samples/     inspections/ (.xlsx) + photos/
└── docs/        reference/ (standards) + superpowers/ (specs)
```

**`UG.py`** — single-file Streamlit app. Runs top-to-bottom each interaction; the sidebar
radio picks the page. `db.is_connected()` gates every live call (falls back to `zone_data`
demo data when there's no DB).

**`db.py`** — all read/write, no UI. Key functions:

| Function | Does |
|---|---|
| `get_connection()` / `is_connected()` | Open a connection (per `DB_ENGINE`) / availability gate |
| `create_tables()` | Create tables if missing |
| `save_inspection(data)` / `load_inspection(id)` | Upsert / fetch an inspection |
| `get_manholes_df()` / `get_inspections_df()` | DataFrames for the UI |
| `update_manhole_health_scores()` | Recompute & store each manhole's `health_score` |
| `calculate_health_scores(zone)` | Component breakdown for the Health Index page |
| `get_phase_trend()` | ↑/↓/→ per phase from the last two dates |
| `predict_remaining_life(zone)` | Per-manhole remaining-life forecasts |
| `get_manhole_risk_points(zone)` | Per-manhole risk-matrix points (HI × criticality) |
| `save_manhole_visual()` / `load_manhole_visual(name)` | Visual Sheet (JSON sections) |

**`analysis/health_index.py`** — `score_measurement`, `score_label`, `component_hi`,
`health_band`, `likelihood`, `criticality`, `risk`, `priority`, `degradation_rate`,
`remaining_life`, `forecast`. See [§4](#4-how-it-works-the-scoring) for the formulas.

**`analysis/criteria.py`** — the threshold anchors + PD pattern multipliers (kept separate
so standards can be updated without touching the algorithm).

**`zone_data.py`** — `get_zone_names()` and `get_default_manholes_df()` (the demo fallback).

---

## 7. Tests

```bash
cd code
python -m pytest tests/ analysis/tests/ -v
```

| File | What |
|---|---|
| `tests/test_db.py` | `_worst_status()`, `is_connected()`, `_hi_from_row()` (incl. missing-IR handling) |
| `tests/test_phase_trend.py` | `_compute_trend()` across improving/deteriorating/stable/edge cases |
| `tests/test_zone_data.py` | Zone counts, names, default DataFrame |
| `analysis/tests/test_health_index.py` | Scoring, risk matrix, priority, degradation, remaining-life, confidence |
| `analysis/tests/test_criteria.py` | Interpolation accuracy vs the standard anchors |

All **55 tests** pass and are pure (no database required).
