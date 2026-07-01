# UG.py Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the GPSC Underground Cable Streamlit app with MySQL persistence, Zone 1–9 GPS map matching CC-03 drawings, and a weighted Health Index calculator.

**Architecture:** Three helper modules (`db.py`, `zone_data.py`) extracted from `UG.py`. `db.py` handles all MySQL CRUD via `mysql-connector-python`; if the DB is unreachable the app falls back to session state. `zone_data.py` holds the static CC-03 zone/asset structure as the default dataset.

**Tech Stack:** Python 3, Streamlit, Folium, mysql-connector-python, python-dotenv, pandas

---

## Task 1: Project Setup

**Files:**
- Create: `code/requirements.txt`
- Create: `code/.env.template`

- [ ] **Step 1: Create requirements.txt**

```text
streamlit
streamlit-folium
folium
pandas
mysql-connector-python
python-dotenv
```

Save to `code/requirements.txt`.

- [ ] **Step 2: Create .env.template**

```text
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password_here
DB_NAME=ugcable
```

Save to `code/.env.template`.

- [ ] **Step 3: Copy template to .env and fill in your MySQL password**

Copy `code/.env.template` to `code/.env`, then open `code/.env` and set your actual MySQL password. The `.env` file should NOT be committed to git.

- [ ] **Step 4: Install dependencies**

Run:
```
cd code
pip install -r requirements.txt
```

Expected: All packages install without error.

---

## Task 2: zone_data.py — CC-03 Zone Structure

**Files:**
- Create: `code/zone_data.py`
- Create: `code/tests/test_zone_data.py`

- [ ] **Step 1: Write the failing test**

Create `code/tests/__init__.py` (empty file), then create `code/tests/test_zone_data.py`:

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import zone_data
import pandas as pd

def test_all_nine_zones_present():
    names = zone_data.get_zone_names()
    for i in range(1, 10):
        assert f"Zone {i}" in names, f"Zone {i} missing"

def test_get_zone_names_includes_all_zones():
    names = zone_data.get_zone_names()
    assert names[0] == "All Zones"
    assert len(names) == 10  # All Zones + 9 zones

def test_default_manholes_df_has_required_columns():
    df = zone_data.get_default_manholes_df()
    for col in ["Name", "Zone", "Latitude", "Longitude", "Status", "Last Inspected", "Health Score"]:
        assert col in df.columns, f"Column '{col}' missing"

def test_default_manholes_df_has_rows_for_all_zones():
    df = zone_data.get_default_manholes_df()
    for i in range(1, 10):
        assert f"Zone {i}" in df["Zone"].values, f"Zone {i} has no rows"

def test_all_coordinates_are_nonzero():
    df = zone_data.get_default_manholes_df()
    assert (df["Latitude"] != 0).all(), "Some latitudes are 0"
    assert (df["Longitude"] != 0).all(), "Some longitudes are 0"
```

- [ ] **Step 2: Run test to verify it fails**

```
cd code
python -m pytest tests/test_zone_data.py -v
```

Expected: ModuleNotFoundError or ImportError (zone_data.py doesn't exist yet).

- [ ] **Step 3: Create code/zone_data.py**

```python
import pandas as pd

ZONES = {
    "Zone 1": {
        "description": "GLOW ENERGY area — THPP2, NPC, SPX, RIBERS",
        "center_lat": 12.6850, "center_lon": 101.1200,
        "assets": [
            "GLOW ENERGY S/S", "THPP2", "NPC", "SPX",
            "RIBERS (GATSBY)", "MH-1-001", "MH-1-002", "MH-1-003",
        ],
    },
    "Zone 2": {
        "description": "VINYTHAI, ATTEC, OCS4 area",
        "center_lat": 12.6900, "center_lon": 101.1350,
        "assets": [
            "VINYTHAI S/S", "ATTEC S/S", "OCS4 S/S",
            "GLOW ENERGY CLAF S/S", "MH-2-001", "MH-2-002", "MH-2-003",
        ],
    },
    "Zone 3": {
        "description": "GPSC CUP, THASCO, PTTGC area",
        "center_lat": 12.6750, "center_lon": 101.1450,
        "assets": [
            "GPSC CUP S/S", "THASCO S/S", "GCC S/S", "TCA S/S",
            "PTTGC-41", "TPAC1", "TPAC2", "MH-3-001", "MH-3-002",
        ],
    },
    "Zone 4": {
        "description": "KURARAY, ZEON, NCT, ENVICCO area",
        "center_lat": 12.6650, "center_lon": 101.1300,
        "assets": [
            "KURARAY S/S", "ZEON S/S", "NCT S/S", "ENVICCO S/S",
            "MTTP2", "DOW S/S", "MH-4-001", "MH-4-002",
        ],
    },
    "Zone 5": {
        "description": "ROC, GLOW ENERGY-RC1 area",
        "center_lat": 12.6950, "center_lon": 101.1150,
        "assets": [
            "ROC", "GLOW ENERGY-RC1", "MH-5-001", "MH-5-002",
        ],
    },
    "Zone 6": {
        "description": "GLOW ENERGY extension, OCS area",
        "center_lat": 12.7000, "center_lon": 101.1250,
        "assets": [
            "OCS S/S", "GLOW ENERGY-RC1 EXT", "MH-6-001", "MH-6-002",
        ],
    },
    "Zone 7": {
        "description": "ATCM2, RY2, CUP2, MCC area",
        "center_lat": 12.6600, "center_lon": 101.1450,
        "assets": [
            "ATCM2 S/S", "RY2 S/S", "CUP2 S/S", "MCC S/S", "MH-7-001",
        ],
    },
    "Zone 8": {
        "description": "GPPP2 & GPPP3, RTC area",
        "center_lat": 12.6700, "center_lon": 101.1550,
        "assets": [
            "GPPP2&3 S/S", "RTC S/S", "MH-8-001", "MH-8-002",
        ],
    },
    "Zone 9": {
        "description": "GPSC CUP1, RMU, GCC, THASCO, BIG, S&L large zone",
        "center_lat": 12.6800, "center_lon": 101.1600,
        "assets": [
            "GPSC CUP1 S/S", "RMU ZCT", "GCC S/S", "GC OXRANCE S/S",
            "TOC", "TOGCC", "THASCO S/S", "BIG S/S", "S&L S/S",
            "PTTAC S/S", "VCR S/S", "POH S/S", "BPA S/S",
            "TEA S/S", "SMPC", "MH-9-001", "MH-9-002", "MH-9-003",
        ],
    },
}


def get_zone_names():
    return ["All Zones"] + list(ZONES.keys())


def get_default_manholes_df():
    rows = []
    for zone, data in ZONES.items():
        n = len(data["assets"])
        for i, asset in enumerate(data["assets"]):
            offset_lat = (i - n / 2) * 0.0008
            offset_lon = (i % 3 - 1) * 0.0006
            rows.append({
                "Name": asset,
                "Zone": zone,
                "Latitude": round(data["center_lat"] + offset_lat, 6),
                "Longitude": round(data["center_lon"] + offset_lon, 6),
                "Status": "Normal",
                "Last Inspected": "",
                "Health Score": 0.0,
            })
    return pd.DataFrame(rows)
```

- [ ] **Step 4: Run tests to verify they pass**

```
cd code
python -m pytest tests/test_zone_data.py -v
```

Expected: 5 tests PASS.

---

## Task 3: db.py — MySQL Connection and All CRUD

**Files:**
- Create: `code/db.py`
- Create: `code/tests/test_db.py`

- [ ] **Step 1: Write the failing test (pure functions only)**

Create `code/tests/test_db.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

```
cd code
python -m pytest tests/test_db.py -v
```

Expected: ModuleNotFoundError (db.py doesn't exist yet).

- [ ] **Step 3: Create code/db.py**

```python
import os
import mysql.connector
from dotenv import load_dotenv
import pandas as pd
from datetime import date

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


def get_connection():
    try:
        return mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", ""),
            database=os.getenv("DB_NAME", "ugcable"),
        )
    except Exception:
        return None


def is_connected():
    conn = get_connection()
    if conn:
        conn.close()
        return True
    return False


def create_tables():
    conn = get_connection()
    if not conn:
        return False
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS inspections (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone VARCHAR(10),
            manhole_name VARCHAR(100),
            manhole_location VARCHAR(200),
            cable_code VARCHAR(100),
            cable_type VARCHAR(100),
            cable_mfg VARCHAR(100),
            cross_section FLOAT,
            mfg_year VARCHAR(10),
            inspect_date DATE,
            ambient_temp FLOAT,
            humidity FLOAT,
            joint_type VARCHAR(100),
            link_box_status VARCHAR(20),
            visual_jacket_a VARCHAR(20),
            visual_jacket_b VARCHAR(20),
            visual_jacket_c VARCHAR(20),
            ir_status VARCHAR(20),
            pd_status VARCHAR(20),
            current_status VARCHAR(20),
            overall_status VARCHAR(20),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS manholes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) UNIQUE,
            zone VARCHAR(10),
            latitude DOUBLE DEFAULT 0.0,
            longitude DOUBLE DEFAULT 0.0,
            status VARCHAR(20) DEFAULT 'Normal',
            last_inspected DATE,
            health_score FLOAT DEFAULT 0.0
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS health_scores (
            id INT AUTO_INCREMENT PRIMARY KEY,
            manhole_name VARCHAR(100),
            zone VARCHAR(10),
            assessed_date DATE,
            score_aging FLOAT,
            score_feeder FLOAT,
            score_cable FLOAT,
            score_joint FLOAT,
            score_manhole_col FLOAT,
            score_spare FLOAT,
            likelihood INT,
            consequence INT,
            weight_mode VARCHAR(20),
            weighted_hi FLOAT
        )
    """)
    conn.commit()
    conn.close()
    return True


def _worst_status(*statuses):
    rank = {"Abnormal": 2, "Monitor": 1, "Normal": 0}
    return max(statuses, key=lambda s: rank.get(s, 0))


def save_inspection(data: dict) -> bool:
    conn = get_connection()
    if not conn:
        return False
    overall = _worst_status(
        data.get("visual_jacket_a", "Normal"),
        data.get("visual_jacket_b", "Normal"),
        data.get("visual_jacket_c", "Normal"),
        data.get("link_box_status", "Normal"),
        data.get("ir_status", "Normal"),
        data.get("pd_status", "Normal"),
        data.get("current_status", "Normal"),
    )
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO inspections (
            zone, manhole_name, manhole_location, cable_code, cable_type,
            cable_mfg, cross_section, mfg_year, inspect_date, ambient_temp,
            humidity, joint_type, link_box_status, visual_jacket_a,
            visual_jacket_b, visual_jacket_c, ir_status, pd_status,
            current_status, overall_status
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (
        data.get("zone"), data.get("manhole_name"), data.get("manhole_location"),
        data.get("cable_code"), data.get("cable_type"), data.get("cable_mfg"),
        data.get("cross_section"), data.get("mfg_year"), data.get("inspect_date"),
        data.get("ambient_temp"), data.get("humidity"), data.get("joint_type"),
        data.get("link_box_status"),
        data.get("visual_jacket_a"), data.get("visual_jacket_b"), data.get("visual_jacket_c"),
        data.get("ir_status"), data.get("pd_status"), data.get("current_status"), overall,
    ))
    cursor.execute("""
        INSERT INTO manholes (name, zone, status, last_inspected)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            zone = VALUES(zone),
            status = VALUES(status),
            last_inspected = VALUES(last_inspected)
    """, (data.get("manhole_name"), data.get("zone"), overall, data.get("inspect_date")))
    conn.commit()
    conn.close()
    return True


def list_inspections():
    conn = get_connection()
    if not conn:
        return []
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, CONCAT(IFNULL(zone,''), ' | ', IFNULL(manhole_name,''), ' | ', IFNULL(inspect_date,''))
        FROM inspections ORDER BY created_at DESC LIMIT 100
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows


def load_inspection(inspection_id: int) -> dict:
    conn = get_connection()
    if not conn:
        return {}
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM inspections WHERE id = %s", (inspection_id,))
    row = cursor.fetchone()
    conn.close()
    return row or {}


def get_manholes_df(zone: str = None) -> pd.DataFrame:
    conn = get_connection()
    if not conn:
        return pd.DataFrame()
    query = """SELECT name AS Name, zone AS Zone,
                      latitude AS Latitude, longitude AS Longitude,
                      status AS Status,
                      IFNULL(CAST(last_inspected AS CHAR), '') AS `Last Inspected`,
                      IFNULL(health_score, 0.0) AS `Health Score`
               FROM manholes"""
    params = []
    if zone and zone != "All Zones":
        query += " WHERE zone = %s"
        params.append(zone)
    cursor = conn.cursor(dictionary=True)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def upsert_manhole(row: dict) -> bool:
    conn = get_connection()
    if not conn:
        return False
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO manholes (name, zone, latitude, longitude, status)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            zone = VALUES(zone),
            latitude = VALUES(latitude),
            longitude = VALUES(longitude),
            status = VALUES(status)
    """, (
        row.get("Name"), row.get("Zone"),
        row.get("Latitude", 0.0), row.get("Longitude", 0.0),
        row.get("Status", "Normal"),
    ))
    conn.commit()
    conn.close()
    return True
```

- [ ] **Step 4: Run tests to verify they pass**

```
cd code
python -m pytest tests/test_db.py -v
```

Expected: 5 tests PASS.

---

## Task 4: MySQL Database Setup

**Files:** None (MySQL commands only)

- [ ] **Step 1: Open MySQL and create the database**

Open MySQL Workbench or the MySQL command line, then run:

```sql
CREATE DATABASE IF NOT EXISTS ugcable CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

- [ ] **Step 2: Verify db.py can connect and create tables**

```
cd code
python -c "import db; print('Connected:', db.is_connected()); print('Tables created:', db.create_tables())"
```

Expected output:
```
Connected: True
Tables created: True
```

If `Connected: False`, open `code/.env` and check that `DB_PASSWORD` matches your MySQL root password.

---

## Task 5: UG.py Tab 1 — Zone Selector, Load Past Record, Save to MySQL

**Files:**
- Modify: `code/UG.py` (Tab 1 section, lines 27–195)

- [ ] **Step 1: Add imports and DB init at the top of UG.py**

Replace the top of `code/UG.py` (the existing imports block) with:

```python
import streamlit as st
import pandas as pd
from datetime import datetime
from streamlit_folium import st_folium
import folium
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import db
import zone_data

# Page configuration
st.set_page_config(page_title="GPSC Systems", layout="wide")

# Initialise DB tables once per session
if "db_init_done" not in st.session_state:
    db.create_tables()
    st.session_state.db_init_done = True
```

- [ ] **Step 2: Replace the Tab 1 block (everything under `if page == "Underground Cable Inspection Sheet":`) with the following**

```python
if page == "Underground Cable Inspection Sheet":
    st.title("Underground Cable Inspection Sheet")
    st.subheader("Global Power Synergy Public Company Limited (GPSC)")

    # DB connection banner
    db_ok = db.is_connected()
    if db_ok:
        st.success("MySQL connected — records will be saved to database.")
    else:
        st.warning("MySQL not connected — data saved to session only.")

    # Load past record
    with st.expander("Load Past Inspection Record"):
        records = db.list_inspections() if db_ok else []
        if records:
            options = {label: rid for rid, label in records}
            selected_label = st.selectbox("Select record:", list(options.keys()), key="load_record_select")
            if st.button("Load Selected Record"):
                loaded = db.load_inspection(options[selected_label])
                st.session_state["loaded_record"] = loaded
                st.rerun()
        else:
            st.info("No saved records found." if db_ok else "Connect to MySQL to load past records.")

    loaded = st.session_state.get("loaded_record", {})
    st.markdown("---")

    # 1. General Information
    st.header("General Information")
    col1, col2, col3 = st.columns(3)

    with col1:
        manhole_name = st.text_input("Manhole Name / Cable feeder name:", value=loaded.get("manhole_name", ""))
        manhole_location = st.text_input("Manhole Location:", value=loaded.get("manhole_location", ""))
        cable_code = st.text_input("Cable code:", value=loaded.get("cable_code", ""))

    with col2:
        cable_type = st.text_input("Cable Type:", value=loaded.get("cable_type", ""))
        cable_mfg = st.text_input("Cable Manufacturer:", value=loaded.get("cable_mfg", ""))
        cross_section = st.number_input("Cross section area (mm):", min_value=0.0, step=0.1,
                                        value=float(loaded.get("cross_section", 0.0)))

    with col3:
        zone_sel = st.selectbox("Zone:", zone_data.get_zone_names()[1:],
                                index=zone_data.get_zone_names()[1:].index(loaded["zone"])
                                if loaded.get("zone") in zone_data.get_zone_names()[1:] else 0)
        mfg_year = st.text_input("Manufacturing year:", value=loaded.get("mfg_year", ""))
        default_date = loaded.get("inspect_date", datetime.now().date())
        if isinstance(default_date, str):
            from datetime import date as date_type
            try:
                default_date = date_type.fromisoformat(default_date)
            except Exception:
                default_date = datetime.now().date()
        inspect_date = st.date_input("Date:", default_date)
        ambient_temp = st.number_input("Ambient temp. (C):", min_value=0.0, step=0.1,
                                       value=float(loaded.get("ambient_temp", 0.0)))
        humidity = st.number_input("Humidity (%):", min_value=0.0, max_value=100.0, step=0.1,
                                   value=float(loaded.get("humidity", 0.0)))

    st.markdown("---")

    # 2. Splicing joint type check & Link Box
    st.header("Splicing Joint Type Check & Link Box")
    col_joint1, col_joint2 = st.columns(2)

    with col_joint1:
        st.subheader("Splicing joint type check")
        joint_type = st.radio(
            "Select Splicing Joint Type:",
            ["No splices", "Conductor splices straight through cable",
             "Conductor splices solidly ground cable",
             "Conductor splices isolated ground cable",
             "Conductor splices cross bond cable"],
            index=0,
        )
        joint_note = st.text_input("Note (Splicing joint):")

    with col_joint2:
        st.subheader("Link box cross bond")
        link_box_status = st.radio(
            "Link box status:",
            ["Normal", "Monitor", "Abnormal"],
            index=["Normal", "Monitor", "Abnormal"].index(loaded.get("link_box_status", "Normal")),
            horizontal=True,
        )
        shield_cross_bond = st.text_input("Shield cross bond cable:")
        link_box_note = st.text_input("Note (Link box):")

    st.markdown("---")

    # 3. Cable visual inspection result
    st.header("Cable Visual Inspection Result")
    visual_items = ["Cable jackets", "Cable joints", "Cable shield grounding"]
    visual_data = {
        "Inspection Item": visual_items,
        "Phase A": [loaded.get("visual_jacket_a", "Normal")] + ["Normal"] * 2,
        "Phase B": [loaded.get("visual_jacket_b", "Normal")] + ["Normal"] * 2,
        "Phase C": [loaded.get("visual_jacket_c", "Normal")] + ["Normal"] * 2,
        "Remark/Found": [""] * 3,
    }
    df_visual = pd.DataFrame(visual_data)
    edited_visual_df = st.data_editor(
        df_visual,
        column_config={
            "Phase A": st.column_config.SelectboxColumn(options=["Normal", "Monitor", "Abnormal"]),
            "Phase B": st.column_config.SelectboxColumn(options=["Normal", "Monitor", "Abnormal"]),
            "Phase C": st.column_config.SelectboxColumn(options=["Normal", "Monitor", "Abnormal"]),
            "Remark/Found": st.column_config.TextColumn(width="large"),
        },
        disabled=["Inspection Item"],
        hide_index=True,
        key="visual_editor",
    )

    st.markdown("---")

    # 4. Current Measuring results
    st.header("Current Measuring Results")
    current_status = st.radio("Current measurement summary:",
                              ["Normal", "Monitor", "Abnormal"],
                              index=["Normal", "Monitor", "Abnormal"].index(loaded.get("current_status", "Normal")),
                              horizontal=True)
    st.info("Note: If results have different current, must re-check.")
    col_curr1, col_curr2 = st.columns(2)
    with col_curr1:
        st.subheader("Load Current (Amp)")
        curr_data = {
            "Measurement": ["Control room", "Load current (No Joint)",
                            "Load current (From Source)", "Load current (To load)"],
            "Phase A": [0.0] * 4, "Phase B": [0.0] * 4, "Phase C": [0.0] * 4,
        }
        edited_curr_df = st.data_editor(pd.DataFrame(curr_data), hide_index=True, key="curr_editor")
    with col_curr2:
        st.subheader("Shield Current (Amp)")
        shield_data = {
            "Combination 1": ["A-G", "A-B", "A-C"], "Value 1 (A)": [0.0] * 3,
            "Combination 2": ["B-G", "C-G", "B-C"], "Value 2 (A)": [0.0] * 3,
            "Combination 3": ["C-A", "C-B", "B-A"], "Value 3 (A)": [0.0] * 3,
        }
        edited_shield_df = st.data_editor(pd.DataFrame(shield_data), hide_index=True, key="shield_editor")
    st.text_input("Remark (Current Measurement):")
    st.markdown("---")

    # 5. Infrared thermography
    st.header("Infrared Thermography Inspection Results")
    ir_status = st.radio("IR summary:",
                         ["Normal", "Monitor", "Abnormal"],
                         index=["Normal", "Monitor", "Abnormal"].index(loaded.get("ir_status", "Normal")),
                         horizontal=True)
    st.warning("If found different temperature > 3 C, must check and investigate problem.")
    ir_data = {
        "Phase": ["Cable Phase A.", "Cable Phase B.", "Cable Phase C."],
        "Cable Joint (°C)": [0.0] * 3, "Ground wire (°C)": [0.0] * 3, "Remark": [""] * 3,
    }
    edited_ir_df = st.data_editor(pd.DataFrame(ir_data), disabled=["Phase"], hide_index=True, key="ir_editor")
    st.markdown("---")

    # 6. Partial discharge
    st.header("Partial Discharge Monitoring Results")
    pd_status = st.radio("PD summary:",
                         ["Normal", "Monitor", "Abnormal"],
                         index=["Normal", "Monitor", "Abnormal"].index(loaded.get("pd_status", "Normal")),
                         horizontal=True)
    st.info("If found Internal Partial discharge patterns on cable, must re-check to confirm the signal.")
    pd_data = {
        "Partial discharge pattern": ["Not found pattern.", "Corona Pattern.", "Surface Pattern.", "Internal Pattern."],
        "Phase A (mV)": [0.0] * 4, "Phase B (mV)": [0.0] * 4, "Phase C (mV)": [0.0] * 4,
    }
    edited_pd_df = st.data_editor(pd.DataFrame(pd_data),
                                  disabled=["Partial discharge pattern"], hide_index=True, key="pd_editor")
    st.markdown("---")

    # 7. Responsibility
    st.header("Responsibility")
    resp_data = {
        "Role": ["Company", "Name", "Signature", "Date"],
        "Inspected": ["", "", "", ""], "Witnessed": ["", "", "", ""], "Reviewed": ["", "", "", ""],
    }
    edited_resp_df = st.data_editor(pd.DataFrame(resp_data), disabled=["Role"], hide_index=True, key="resp_editor")
    st.markdown("---")

    # Save button
    if st.button("Save Inspection Report", type="primary", use_container_width=True):
        record = {
            "zone": zone_sel,
            "manhole_name": manhole_name,
            "manhole_location": manhole_location,
            "cable_code": cable_code,
            "cable_type": cable_type,
            "cable_mfg": cable_mfg,
            "cross_section": cross_section,
            "mfg_year": mfg_year,
            "inspect_date": inspect_date,
            "ambient_temp": ambient_temp,
            "humidity": humidity,
            "joint_type": joint_type,
            "link_box_status": link_box_status,
            "visual_jacket_a": edited_visual_df.iloc[0]["Phase A"],
            "visual_jacket_b": edited_visual_df.iloc[0]["Phase B"],
            "visual_jacket_c": edited_visual_df.iloc[0]["Phase C"],
            "ir_status": ir_status,
            "pd_status": pd_status,
            "current_status": current_status,
        }
        if db_ok:
            if db.save_inspection(record):
                st.success("Inspection report saved to MySQL database!")
                st.session_state.pop("loaded_record", None)
            else:
                st.error("Failed to save to database.")
        else:
            st.session_state["last_inspection"] = record
            st.success("Saved to session (MySQL not connected).")
```

- [ ] **Step 3: Restart Streamlit and verify Tab 1 renders without error**

Kill any running Streamlit process, then:
```
cd d:\Claude\UG
python -m streamlit run code/UG.py
```

Open http://localhost:8501. Navigate to Tab 1.
- Confirm Zone selector appears in the third column of General Information.
- Confirm "Load Past Inspection Record" expander appears at the top.
- Confirm the yellow or green DB banner shows correctly.
- Fill in Manhole Name and Zone, click Save — confirm success message appears.

---

## Task 6: UG.py Tab 2 — Zone-Based Map with Colored Pins and Tooltips

**Files:**
- Modify: `code/UG.py` (Tab 2 section, `elif page == "Manhole GPS Mapping":`)

- [ ] **Step 1: Replace the entire Tab 2 block with the following**

```python
elif page == "Manhole GPS Mapping":
    st.title("Underground Manhole GPS Mapping")
    st.caption("Zone-based cable network map. Pin color = condition. Hover for details.")
    st.markdown("---")

    db_ok = db.is_connected()

    zone_filter = st.selectbox(
        "Filter by Zone:", zone_data.get_zone_names(), key="map_zone_filter"
    )

    # Load manhole data: DB → fallback to zone_data defaults
    if db_ok:
        df_map = db.get_manholes_df(None if zone_filter == "All Zones" else zone_filter)
        if df_map.empty:
            df_map = zone_data.get_default_manholes_df()
            if zone_filter != "All Zones":
                df_map = df_map[df_map["Zone"] == zone_filter].reset_index(drop=True)
    else:
        df_map = zone_data.get_default_manholes_df()
        if zone_filter != "All Zones":
            df_map = df_map[df_map["Zone"] == zone_filter].reset_index(drop=True)

    col_map_left, col_map_right = st.columns([1, 2])

    with col_map_left:
        st.subheader("Manage Asset Coordinates")
        st.write("Edit coordinates or status. Click **Save to DB** to persist changes.")

        edited_gps_df = st.data_editor(
            df_map,
            column_config={
                "Name": st.column_config.TextColumn("Asset Name", required=True),
                "Zone": st.column_config.SelectboxColumn("Zone", options=zone_data.get_zone_names()[1:]),
                "Latitude": st.column_config.NumberColumn("Latitude (N)", format="%.6f", required=True),
                "Longitude": st.column_config.NumberColumn("Longitude (E)", format="%.6f", required=True),
                "Status": st.column_config.SelectboxColumn("Status", options=["Normal", "Monitor", "Abnormal"]),
                "Last Inspected": st.column_config.TextColumn("Last Inspected"),
                "Health Score": st.column_config.NumberColumn("Health Score (%)", format="%.1f%%"),
            },
            num_rows="dynamic",
            hide_index=True,
            key="gps_table_editor",
        )

        if db_ok:
            if st.button("Save Coordinates to DB", use_container_width=True):
                for _, row in edited_gps_df.iterrows():
                    db.upsert_manhole(row.to_dict())
                st.success("Coordinates saved to database.")
        else:
            st.info("Connect MySQL to save coordinates permanently.")

        # Legend
        st.markdown("---")
        st.write("**Pin Color Legend:**")
        st.markdown("🔵 Normal &nbsp;&nbsp; 🟠 Monitor &nbsp;&nbsp; 🔴 Abnormal")

    with col_map_right:
        st.subheader("Underground Cable Network Map")

        valid_df = edited_gps_df[
            pd.notna(edited_gps_df["Latitude"]) &
            pd.notna(edited_gps_df["Longitude"]) &
            (edited_gps_df["Latitude"].astype(float) != 0) &
            (edited_gps_df["Longitude"].astype(float) != 0)
        ].copy()

        if valid_df.empty:
            st.info("Enter GPS coordinates in the table to display pins on the map.")
        else:
            avg_lat = valid_df["Latitude"].astype(float).mean()
            avg_lon = valid_df["Longitude"].astype(float).mean()
            m = folium.Map(location=[avg_lat, avg_lon], zoom_start=14, control_scale=True)

            icon_color_map = {"Normal": "blue", "Monitor": "orange", "Abnormal": "red"}
            line_color_map = {"Normal": "#4da6ff", "Monitor": "#ffc107", "Abnormal": "#dc3545"}
            badge_color_map = {"Normal": "#2ea44f", "Monitor": "#ffc107", "Abnormal": "#dc3545"}

            zones_in_data = sorted(valid_df["Zone"].unique()) if "Zone" in valid_df.columns else ["All"]

            for zone in zones_in_data:
                zone_df = valid_df[valid_df["Zone"] == zone] if "Zone" in valid_df.columns else valid_df
                zone_coords = []

                # Determine zone worst status for line color
                statuses = zone_df["Status"].tolist() if "Status" in zone_df.columns else ["Normal"]
                if "Abnormal" in statuses:
                    zone_status = "Abnormal"
                elif "Monitor" in statuses:
                    zone_status = "Monitor"
                else:
                    zone_status = "Normal"

                for _, row in zone_df.iterrows():
                    lat = float(row["Latitude"])
                    lon = float(row["Longitude"])
                    zone_coords.append([lat, lon])
                    status = str(row.get("Status", "Normal"))
                    health = float(row.get("Health Score", 0.0)) if row.get("Health Score") not in ("", None) else 0.0
                    last_insp = str(row.get("Last Inspected", "")) or "Not inspected"
                    badge_col = badge_color_map.get(status, "#2ea44f")

                    popup_html = f"""
                    <div style="font-family:sans-serif;min-width:190px;padding:4px">
                        <b style="font-size:14px">{row['Name']}</b><br>
                        <span style="background:{badge_col};color:{'black' if status=='Monitor' else 'white'};
                            padding:2px 8px;border-radius:4px;font-size:11px;margin-top:4px;display:inline-block">
                            {status}
                        </span>
                        <br><br>
                        <b>Zone:</b> {zone}<br>
                        <b>Last Inspected:</b> {last_insp}<br>
                        <b>Health Score:</b> {health:.1f}%
                    </div>
                    """

                    folium.Marker(
                        location=[lat, lon],
                        popup=folium.Popup(popup_html, max_width=230),
                        tooltip=f"{row['Name']} | {status}",
                        icon=folium.Icon(color=icon_color_map.get(status, "blue"), icon="info-sign"),
                    ).add_to(m)

                # Cable route line for this zone
                if len(zone_coords) > 1:
                    folium.PolyLine(
                        locations=zone_coords,
                        color=line_color_map.get(zone_status, "#4da6ff"),
                        weight=3,
                        opacity=0.75,
                        tooltip=f"{zone} Cable Route ({zone_status})",
                    ).add_to(m)

                # Zone label at centroid
                if zone_coords:
                    c_lat = sum(c[0] for c in zone_coords) / len(zone_coords)
                    c_lon = sum(c[1] for c in zone_coords) / len(zone_coords)
                    folium.Marker(
                        location=[c_lat, c_lon],
                        icon=folium.DivIcon(
                            html=f'<div style="font-size:11px;font-weight:bold;color:#222;'
                                 f'background:rgba(255,255,255,0.85);padding:2px 6px;'
                                 f'border-radius:4px;white-space:nowrap;border:1px solid #ccc">'
                                 f'{zone}</div>',
                            icon_size=(65, 22),
                            icon_anchor=(32, 11),
                        ),
                    ).add_to(m)

            st_folium(m, width="100%", height=540, returned_objects=[])
```

- [ ] **Step 2: Restart Streamlit and verify Tab 2**

```
cd d:\Claude\UG
python -m streamlit run code/UG.py
```

Navigate to **Manhole GPS Mapping**:
- Confirm the Zone filter dropdown shows "All Zones" through "Zone 9".
- Confirm pins appear on the map (default coordinates loaded from zone_data).
- Hover over a pin — confirm popup shows Name, Zone, Status badge, Last Inspected, Health Score.
- Confirm zone labels appear on the map at each zone's centroid.
- Change Zone filter to "Zone 1" — confirm only Zone 1 assets appear.

---

## Task 7: UG.py Tab 3 — Weight Buttons and Weighted Health Index

**Files:**
- Modify: `code/UG.py` (Tab 3 section, `elif page == "Health Index & Risk Assessment":`)

- [ ] **Step 1: Replace the entire Tab 3 block with the following**

```python
elif page == "Health Index & Risk Assessment":
    st.title("Asset Health Index & Risk Assessment")
    st.caption("Evaluate condition scores and map assets on the standard 5x5 Risk Matrix.")
    st.markdown("---")

    STANDARD_WEIGHTS = [16.67, 16.67, 16.67, 16.67, 16.67, 16.65]
    EXPERT_WEIGHTS   = [15.0,  20.0,  25.0,  20.0,  12.0,   8.0]

    if "hi_weights" not in st.session_state:
        st.session_state.hi_weights = STANDARD_WEIGHTS.copy()

    health_items = [
        "Health Index based on Aging",
        "Feeder Health Index",
        "Cable Health Index",
        "Joint Health Index",
        "Manhole Health Index",
        "Spare Part Availability Index",
    ]

    # Zone filter
    zone_hi = st.selectbox("Filter by Zone:", zone_data.get_zone_names(), key="hi_zone_filter")

    # Weight buttons
    st.subheader("Weight Configuration")
    col_wb1, col_wb2, col_wb3 = st.columns([1, 1, 4])
    with col_wb1:
        if st.button("Standard Weights", use_container_width=True):
            st.session_state.hi_weights = STANDARD_WEIGHTS.copy()
            st.rerun()
    with col_wb2:
        if st.button("Expert Weights", use_container_width=True):
            st.session_state.hi_weights = EXPERT_WEIGHTS.copy()
            st.rerun()
    with col_wb3:
        weight_total = sum(st.session_state.hi_weights)
        if abs(weight_total - 100) > 0.5:
            st.error(f"Weights must sum to 100% (current: {weight_total:.1f}%)")
        else:
            st.info(f"Total weight: {weight_total:.1f}% ✓")

    col_hi_left, col_hi_right = st.columns([4, 3])

    with col_hi_left:
        st.subheader("Condition & Risk Scoring Input")
        st.write("Adjust scores (0–100%), weights, Likelihood and Consequence for each sub-item:")

        initial_health_data = {
            "Asset Parameters / Sub-Items": health_items,
            "Condition Score (%)": [85.0, 90.0, 75.0, 60.0, 45.0, 80.0],
            "Weight (%)": st.session_state.hi_weights,
            "Likelihood (1-5)": [2, 1, 2, 3, 4, 2],
            "Consequence (1-5)": [3, 4, 4, 4, 3, 2],
            "Remarks": [
                "Normal aging profile", "Good current balancing",
                "Minor PD signals noticed", "Temperature slight drift",
                "Water leak found in MH", "Critical spares in stock",
            ],
        }

        df_hi = pd.DataFrame(initial_health_data)
        edited_hi_df = st.data_editor(
            df_hi,
            column_config={
                "Asset Parameters / Sub-Items": st.column_config.TextColumn(width="medium"),
                "Condition Score (%)": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, format="%.1f%%"),
                "Weight (%)": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, format="%.2f%%"),
                "Likelihood (1-5)": st.column_config.SelectboxColumn(options=[1, 2, 3, 4, 5]),
                "Consequence (1-5)": st.column_config.SelectboxColumn(options=[1, 2, 3, 4, 5]),
                "Remarks": st.column_config.TextColumn(width="medium"),
            },
            hide_index=True,
            key="health_index_editor",
        )

        # Update session weights from edited table
        st.session_state.hi_weights = edited_hi_df["Weight (%)"].tolist()

        if not edited_hi_df.empty:
            st.markdown("---")
            total_w = edited_hi_df["Weight (%)"].sum()
            if abs(total_w - 100) <= 0.5:
                weighted_hi = (
                    edited_hi_df["Condition Score (%)"] * edited_hi_df["Weight (%)"] / 100
                ).sum()
                st.metric(label="Weighted System Health Index", value=f"{weighted_hi:.2f}%")
            else:
                st.error(f"Cannot compute Weighted HI — weights sum to {total_w:.1f}%, must equal 100%.")

    with col_hi_right:
        st.subheader("5x5 Risk Matrix Visualization")

        matrix_colors = {
            5: ["Medium", "High",   "High",     "Critical", "Critical"],
            4: ["Medium", "Medium", "High",     "High",     "Critical"],
            3: ["Low",    "Medium", "Medium",   "High",     "High"],
            2: ["Low",    "Low",    "Medium",   "Medium",   "High"],
            1: ["Low",    "Low",    "Low",      "Medium",   "Medium"],
        }
        colors      = {"Low": "#2ea44f", "Medium": "#ffc107", "High": "#fd7e14", "Critical": "#dc3545"}
        text_colors = {"Low": "white",   "Medium": "black",   "High": "white",   "Critical": "white"}

        cells_content = {r: {c: [] for c in range(1, 6)} for r in range(5, 0, -1)}

        for idx, row in edited_hi_df.iterrows():
            l_val = row["Likelihood (1-5)"]
            c_val = row["Consequence (1-5)"]
            short_name = "".join([w[0] for w in row["Asset Parameters / Sub-Items"].replace("Index", "").split() if w])
            if 1 <= l_val <= 5 and 1 <= c_val <= 5:
                cells_content[l_val][c_val].append(short_name)

        html_code = """
        <table style="width:100%;border-collapse:collapse;text-align:center;font-family:sans-serif;font-size:12px;">
            <tr>
                <td rowspan="6" style="font-weight:bold;transform:rotate(-90deg);width:30px;border:none;">Likelihood</td>
                <td style="font-weight:bold;width:30px;border:none;">5</td>
        """
        for r in range(5, 0, -1):
            if r < 5:
                html_code += f'<tr><td style="font-weight:bold;border:none;">{r}</td>'
            for c in range(1, 6):
                risk_lvl = matrix_colors[r][c - 1]
                bg = colors[risk_lvl]
                tc = text_colors[risk_lvl]
                items_in_cell = ", ".join(cells_content[r][c])
                cell_display = (f"<b>{items_in_cell}</b>" if items_in_cell
                                else f"<span style='opacity:0.3;'>{risk_lvl[0]}</span>")
                html_code += (f'<td style="background-color:{bg};color:{tc};border:2px solid white;'
                              f'height:50px;width:18%;vertical-align:middle;">{cell_display}</td>')
            html_code += "</tr>"

        html_code += """
            <tr>
                <td style="border:none;"></td><td style="border:none;"></td>
                <td style="font-weight:bold;border:none;height:25px;">1</td>
                <td style="font-weight:bold;border:none;">2</td>
                <td style="font-weight:bold;border:none;">3</td>
                <td style="font-weight:bold;border:none;">4</td>
                <td style="font-weight:bold;border:none;">5</td>
            </tr>
            <tr>
                <td style="border:none;"></td><td style="border:none;"></td>
                <td colspan="5" style="font-weight:bold;border:none;height:20px;">Consequence</td>
            </tr>
        </table>
        """
        st.markdown(html_code, unsafe_allow_html=True)
        st.markdown("---")
        st.write("**Legend abbreviations plotted on Matrix Grid:**")
        col_lg1, col_lg2 = st.columns(2)
        with col_lg1:
            st.caption("- **HIbA**: Health Index based on Aging")
            st.caption("- **FHI**: Feeder Health Index")
            st.caption("- **CHI**: Cable Health Index")
        with col_lg2:
            st.caption("- **JHI**: Joint Health Index")
            st.caption("- **MHI**: Manhole Health Index")
            st.caption("- **SPAI**: Spare Part Availability Index")
```

- [ ] **Step 2: Restart Streamlit and verify Tab 3**

```
cd d:\Claude\UG
python -m streamlit run code/UG.py
```

Navigate to **Health Index & Risk Assessment**:
- Confirm "Standard Weights" and "Expert Weights" buttons appear.
- Click **Expert Weights** — confirm the Weight (%) column fills with [15, 20, 25, 20, 12, 8].
- Confirm "Weighted System Health Index" metric updates (should be ~75.45% with Expert weights and default scores).
- Click **Standard Weights** — confirm weights reset to ~16.67% each and metric updates.
- Confirm 5×5 risk matrix still plots all 6 sub-items correctly.
- Confirm Zone filter dropdown is present at the top of the tab.

---

## Task 8: Full Integration Smoke Test

**Files:** None (manual verification)

- [ ] **Step 1: Run all unit tests**

```
cd code
python -m pytest tests/ -v
```

Expected: All tests PASS. (No DB tests require a live connection.)

- [ ] **Step 2: Restart app fresh**

Kill any running Streamlit. Run:
```
cd d:\Claude\UG
python -m streamlit run code/UG.py
```

- [ ] **Step 3: Tab 1 — save an inspection record**

1. Select Zone "Zone 3".
2. Enter Manhole Name "GPSC CUP S/S".
3. Select IR Summary "Monitor".
4. Click **Save Inspection Report**.
5. Expected: Green "saved to MySQL database" banner.

- [ ] **Step 4: Tab 1 — reload the saved record**

1. Expand "Load Past Inspection Record".
2. Confirm the record "Zone 3 | GPSC CUP S/S | \<today\>" appears in the dropdown.
3. Click **Load Selected Record**.
4. Expected: Form repopulates with the saved data and Zone = "Zone 3".

- [ ] **Step 5: Tab 2 — verify saved manhole appears with correct color**

1. Navigate to Manhole GPS Mapping.
2. Filter to Zone 3.
3. Confirm "GPSC CUP S/S" appears in the table with Status = "Monitor".
4. Hover over its pin on the map — confirm popup shows Status badge "Monitor" in orange.

- [ ] **Step 6: Tab 3 — verify Expert Weights calculation**

1. Navigate to Health Index & Risk Assessment.
2. Click **Expert Weights**.
3. Expected metric: `Weighted System Health Index ≈ 75.45%`
   (Calculation: 85×0.15 + 90×0.20 + 75×0.25 + 60×0.20 + 45×0.12 + 80×0.08 = 75.45)
