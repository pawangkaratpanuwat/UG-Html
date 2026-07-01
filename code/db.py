import os
import sys
import re as _re
from collections import defaultdict
from dotenv import load_dotenv
import pandas as pd
from datetime import date

try:
    import streamlit as st
except ImportError:
    st = None

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "analysis"))
import health_index as hix  # noqa: E402


def _cfg(key: str, default: str = "") -> str:
    """Read config from env first (local/.env), then Streamlit Cloud secrets."""
    val = os.getenv(key)
    if val:
        return val
    if st is not None:
        try:
            return str(st.secrets.get(key, default))
        except Exception:
            pass
    return default


# ── Database engine selection (MySQL or PostgreSQL) ──────────────────────────
# Set DB_ENGINE=postgres (or postgresql) to use PostgreSQL; anything else (or
# unset) keeps the original MySQL behaviour, so existing deployments are
# unchanged. The query strings throughout this module are written in MySQL
# dialect; _translate() rewrites them to PostgreSQL on the fly when needed.

def _engine() -> str:
    """'postgres' or 'mysql' (default)."""
    e = _cfg("DB_ENGINE", "mysql").strip().lower()
    return "postgres" if e in ("postgres", "postgresql", "pg") else "mysql"


# table -> ON CONFLICT target(s), for translating MySQL upserts to PostgreSQL.
_PG_CONFLICT = {"map_prefs": "id", "manholes": "name",
                "inspections": "manhole_name, inspect_date",
                "manhole_visual": "manhole_name, inspect_date"}


def _translate(sql: str) -> str:
    """Rewrite MySQL-dialect SQL to PostgreSQL. No-op for the MySQL engine."""
    s = sql
    s = s.replace("`", '"')                                        # `id` -> "id"
    s = _re.sub(r"\bIFNULL\s*\(", "COALESCE(", s, flags=_re.I)     # IFNULL -> COALESCE
    s = _re.sub(r"\bAS\s+CHAR\b", "AS TEXT", s, flags=_re.I)       # CAST(x AS CHAR) -> TEXT
    s = _re.sub(r"\bINT\s+AUTO_INCREMENT\s+PRIMARY\s+KEY\b", "SERIAL PRIMARY KEY", s, flags=_re.I)
    s = _re.sub(r"\s+AUTO_INCREMENT\b", "", s, flags=_re.I)
    s = _re.sub(r"\bTINYINT\b", "SMALLINT", s, flags=_re.I)
    s = _re.sub(r"\bDATETIME\b", "TIMESTAMP", s, flags=_re.I)
    s = _re.sub(r"\bDOUBLE\b(?!\s+PRECISION)", "DOUBLE PRECISION", s, flags=_re.I)
    # ALTER TABLE x MODIFY COLUMN col <type> -> ALTER COLUMN col TYPE <type>
    s = _re.sub(r"\bMODIFY\s+COLUMN\s+(\w+)\s+(.+)$", r"ALTER COLUMN \1 TYPE \2", s, flags=_re.I)
    # ADD UNIQUE KEY name (cols) -> ADD CONSTRAINT name UNIQUE (cols)
    s = _re.sub(r"\bADD\s+UNIQUE\s+KEY\s+(\w+)\s*\(", r"ADD CONSTRAINT \1 UNIQUE (", s, flags=_re.I)
    # Upsert: ON DUPLICATE KEY UPDATE ... VALUES(col) -> ON CONFLICT (...) DO UPDATE SET ... EXCLUDED.col
    if _re.search(r"ON\s+DUPLICATE\s+KEY\s+UPDATE", s, flags=_re.I):
        m = _re.search(r'INSERT\s+INTO\s+"?(\w+)"?', s, flags=_re.I)
        target = _PG_CONFLICT.get(m.group(1).lower(), "id") if m else "id"
        s = _re.sub(r"ON\s+DUPLICATE\s+KEY\s+UPDATE", "ON CONFLICT (" + target + ") DO UPDATE SET", s, flags=_re.I)
        s = _re.sub(r"\bVALUES\s*\(\s*(\w+)\s*\)", r"EXCLUDED.\1", s, flags=_re.I)
    return s


class _CIDict(dict):
    """Case-insensitive key lookup, so row['Name'] still works if PostgreSQL folds
    an unquoted column alias to lowercase. MySQL rows are untouched."""
    def __init__(self, data):
        super().__init__(data)
        self._lc = {str(k).lower(): k for k in data}
    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            rk = self._lc.get(str(key).lower())
            if rk is None:
                raise KeyError(key)
            return super().__getitem__(rk)
    def get(self, key, default=None):
        try:
            return self.__getitem__(key)
        except KeyError:
            return default


class _Cursor:
    """Wraps a DB-API cursor: translates SQL to PostgreSQL on execute and returns
    case-insensitive dict rows. Only used for the PostgreSQL engine."""
    def __init__(self, cur, dictify):
        self._cur = cur
        self._d = dictify
    def execute(self, q, params=None):
        return self._cur.execute(_translate(q), params)
    def executemany(self, q, seq):
        return self._cur.executemany(_translate(q), seq)
    def fetchone(self):
        r = self._cur.fetchone()
        return _CIDict(r) if (self._d and r is not None) else r
    def fetchall(self):
        rows = self._cur.fetchall()
        return [_CIDict(r) for r in rows] if self._d else rows
    def __iter__(self):
        return iter(self.fetchall())
    def __getattr__(self, name):
        return getattr(self._cur, name)


def _dict_cursor(conn):
    """Dict-row cursor for the active engine."""
    if _engine() == "postgres":
        import psycopg2.extras
        return _Cursor(conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor), dictify=True)
    return conn.cursor(dictionary=True)


def _plain_cursor(conn):
    """Tuple-row cursor for the active engine."""
    if _engine() == "postgres":
        return _Cursor(conn.cursor(), dictify=False)
    return conn.cursor()


def _ping(conn):
    """Liveness check + reconnect, per engine. Raises on a dead connection."""
    if _engine() == "postgres":
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.fetchone()
        cur.close()
    else:
        conn.ping(reconnect=True, attempts=1, delay=0)


def _connect_raw():
    host = _cfg("DB_HOST", "localhost")
    if _engine() == "postgres":
        import psycopg2
        conn = psycopg2.connect(
            host=host,
            port=int(_cfg("DB_PORT", "5432")),
            user=_cfg("DB_USER", "postgres"),
            password=_cfg("DB_PASSWORD", ""),
            dbname=_cfg("DB_NAME", "ugcable"),
            connect_timeout=10,
            sslmode=_cfg("DB_SSLMODE", "prefer"),
        )
        # autocommit mirrors the MySQL setup below and, crucially, keeps each
        # idempotent "ADD COLUMN" migration independent — a duplicate-column
        # error would otherwise abort the whole transaction in PostgreSQL.
        conn.autocommit = True
        return conn

    import mysql.connector
    conn_params = {
        "host": host,
        "port": int(_cfg("DB_PORT", "3306")),
        "user": _cfg("DB_USER", "root"),
        "password": _cfg("DB_PASSWORD", ""),
        "database": _cfg("DB_NAME", "ugcable"),
        # autocommit MUST be on for our cached/long-lived connections: with
        # mysql-connector's default (autocommit=False) a bare SELECT opens a
        # transaction that, on a connection kept alive across reruns, is never
        # committed and holds a metadata lock on the table. That lock then
        # blocks every ALTER TABLE in create_tables() indefinitely, hanging
        # the app (blank screen). With autocommit each statement releases
        # immediately; the explicit commit() calls in write paths are then
        # harmless no-ops and the upserts are idempotent regardless.
        "autocommit": True,
    }
    # Aiven strictly enforces SSL. We enable it automatically if the host is Aiven.
    if "aivencloud" in host.lower():
        conn_params["ssl_disabled"] = False
    return mysql.connector.connect(**conn_params)


class _SharedConnProxy:
    """Wraps a long-lived cached connection so callers can keep calling
    close() after each query (as every function in this module already
    does) without tearing down the shared connection for the next caller."""
    def __init__(self, conn):
        self._conn = conn

    def close(self):
        pass

    def __getattr__(self, name):
        return getattr(self._conn, name)


def get_connection():
    # Cache one raw connection per browser session (st.session_state), not
    # process-wide: a process-wide cache (e.g. st.cache_resource) would be
    # shared across concurrent users/threads, and mysql-connector's
    # connection object is not safe for concurrent use from multiple
    # threads at once - two sessions hitting it simultaneously corrupted
    # its internal buffers and crashed the whole server ("double free or
    # corruption"). Each session's script reruns on a single thread, so a
    # session-scoped connection is reused across reruns with no cross-
    # thread sharing risk.
    try:
        ss = st.session_state if st is not None else None
    except Exception:
        ss = None
    if ss is None:
        try:
            return _connect_raw()
        except Exception:
            return None
    raw_conn = ss.get("_db_raw_conn")
    if raw_conn is not None:
        try:
            _ping(raw_conn)
        except Exception:
            raw_conn = None
    if raw_conn is None:
        try:
            raw_conn = _connect_raw()
        except Exception:
            return None
        ss["_db_raw_conn"] = raw_conn
    return _SharedConnProxy(raw_conn)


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
    cursor = _plain_cursor(conn)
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
            feeder_name VARCHAR(100),
            latitude DOUBLE DEFAULT 0.0,
            longitude DOUBLE DEFAULT 0.0,
            ir_value FLOAT DEFAULT NULL,
            pd_value FLOAT DEFAULT NULL,
            tan_delta FLOAT DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS manholes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) UNIQUE,
            zone VARCHAR(10),
            feeder_name VARCHAR(50) DEFAULT NULL,
            phase VARCHAR(5) DEFAULT NULL,
            latitude DOUBLE DEFAULT 0.0,
            longitude DOUBLE DEFAULT 0.0,
            status VARCHAR(20) DEFAULT 'Normal',
            last_inspected DATE,
            health_score FLOAT DEFAULT 0.0,
            has_joint TINYINT DEFAULT 0
        )
    """)
    try:
        cursor.execute(
            "ALTER TABLE manholes ADD COLUMN has_joint TINYINT DEFAULT 0"
        )
    except Exception:
        pass
    try:
        cursor.execute(
            "ALTER TABLE manholes ADD COLUMN phase VARCHAR(5) DEFAULT NULL"
        )
    except Exception:
        pass
    for _ccol, _ctype in [
        ("voltage_class", "VARCHAR(10) DEFAULT 'MV'"),
        ("redundancy",    "VARCHAR(20) DEFAULT 'partial'"),
        ("load_factor",   "FLOAT DEFAULT 0.5"),
    ]:
        try:
            cursor.execute(f"ALTER TABLE manholes ADD COLUMN {_ccol} {_ctype}")
        except Exception:
            pass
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
    # Add feeder_name column if missing
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN feeder_name VARCHAR(100)")
    except Exception:
        pass
    # Add latitude/longitude to inspections if missing
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN latitude DOUBLE DEFAULT 0.0")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN longitude DOUBLE DEFAULT 0.0")
    except Exception:
        pass
    # Add numeric measurement columns to inspections if missing
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN ir_value FLOAT DEFAULT NULL")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN pd_value FLOAT DEFAULT NULL")
    except Exception:
        pass
    try:
        cursor.execute("ALTER TABLE inspections ADD COLUMN tan_delta FLOAT DEFAULT NULL")
    except Exception:
        pass
    for _jcol in ["ir_json", "pd_json", "current_json", "shield_json"]:
        try:
            cursor.execute(f"ALTER TABLE inspections ADD COLUMN {_jcol} TEXT DEFAULT NULL")
        except Exception:
            pass
    for _vcol in ["visual_joint_a", "visual_joint_b", "visual_joint_c",
                  "visual_shield_a", "visual_shield_b", "visual_shield_c"]:
        try:
            cursor.execute(f"ALTER TABLE inspections ADD COLUMN {_vcol} VARCHAR(20) DEFAULT 'Normal'")
        except Exception:
            pass
    for _pcol in ["ir_status_a", "ir_status_b", "ir_status_c",
                  "pd_status_a", "pd_status_b", "pd_status_c",
                  "link_box_a",  "link_box_b",  "link_box_c",
                  "current_a",   "current_b",   "current_c"]:
        try:
            cursor.execute(f"ALTER TABLE inspections ADD COLUMN {_pcol} VARCHAR(20) DEFAULT 'Normal'")
        except Exception:
            pass
    for _ncol in ["note_splicing", "note_link_box", "note_visual",
                  "note_current", "note_ir", "note_pd"]:
        try:
            cursor.execute(f"ALTER TABLE inspections ADD COLUMN {_ncol} TEXT DEFAULT NULL")
        except Exception:
            pass
    try:
        cursor.execute("ALTER TABLE inspections MODIFY COLUMN joint_type VARCHAR(255)")
    except Exception:
        pass
    # Add unique constraint to prevent duplicate imports (same manhole + date)
    try:
        # Remove exact duplicates first (keep highest id)
        cursor.execute("""
            DELETE i1 FROM inspections i1
            INNER JOIN inspections i2
            ON i1.manhole_name = i2.manhole_name
               AND i1.inspect_date = i2.inspect_date
               AND i1.id < i2.id
        """)
        cursor.execute(
            "ALTER TABLE inspections ADD UNIQUE KEY uq_manhole_date (manhole_name, inspect_date)"
        )
    except Exception:
        pass  # constraint already exists
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS map_prefs (
            id INT NOT NULL DEFAULT 1,
            show_icons TINYINT DEFAULT 1,
            show_labels TINYINT DEFAULT 1,
            filter_normal TINYINT DEFAULT 1,
            filter_monitor TINYINT DEFAULT 1,
            filter_abnorm TINYINT DEFAULT 1,
            zones TEXT,
            PRIMARY KEY (id)
        )
    """)
    # Manhole physical/visual inspection sheet (GPSC paper form). Section data
    # is stored as JSON so the schema stays simple and flexible.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS manhole_visual (
            id INT AUTO_INCREMENT PRIMARY KEY,
            manhole_name VARCHAR(100),
            inspect_date DATE,
            location VARCHAR(200),
            manhole_type VARCHAR(100),
            cable_feeder_no VARCHAR(50),
            gps_mark VARCHAR(100),
            room_json TEXT,
            structure_json TEXT,
            structure_note TEXT,
            power_duct_json TEXT,
            control_duct_json TEXT,
            duct_remark TEXT,
            grounding_visual VARCHAR(10),
            ground_rod1 VARCHAR(40),
            ground_rod2 VARCHAR(40),
            grounding_remark TEXT,
            resp_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    try:
        cursor.execute(
            "ALTER TABLE manhole_visual ADD UNIQUE KEY uq_mv_manhole_date (manhole_name, inspect_date)"
        )
    except Exception:
        pass
    conn.commit()
    conn.close()
    return True


def get_map_prefs() -> dict:
    conn = get_connection()
    if not conn:
        return {}
    try:
        cursor = _dict_cursor(conn)
        cursor.execute("SELECT * FROM map_prefs WHERE id = 1")
        row = cursor.fetchone()
        conn.close()
        return row or {}
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return {}


def save_map_prefs(prefs: dict) -> bool:
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = _plain_cursor(conn)
        cursor.execute("""
            INSERT INTO map_prefs (id, show_icons, show_labels, filter_normal,
                                   filter_monitor, filter_abnorm, zones)
            VALUES (1, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                show_icons = VALUES(show_icons),
                show_labels = VALUES(show_labels),
                filter_normal = VALUES(filter_normal),
                filter_monitor = VALUES(filter_monitor),
                filter_abnorm = VALUES(filter_abnorm),
                zones = VALUES(zones)
        """, (
            int(bool(prefs.get("show_icons", True))),
            int(bool(prefs.get("show_labels", True))),
            int(bool(prefs.get("filter_normal", True))),
            int(bool(prefs.get("filter_monitor", True))),
            int(bool(prefs.get("filter_abnorm", True))),
            prefs.get("zones", ""),
        ))
        conn.commit()
        conn.close()
        return True
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return False


_MV_COLS = ("manhole_name", "inspect_date", "location", "manhole_type",
            "cable_feeder_no", "gps_mark", "room_json", "structure_json",
            "structure_note", "power_duct_json", "control_duct_json",
            "duct_remark", "grounding_visual", "ground_rod1", "ground_rod2",
            "grounding_remark", "resp_json")


def save_manhole_visual(data: dict) -> bool:
    """Upsert one manhole physical/visual inspection sheet (keyed by
    manhole_name + inspect_date). JSON sections are passed pre-serialized."""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = _plain_cursor(conn)
        _cols = ", ".join(_MV_COLS)
        _ph = ", ".join(["%s"] * len(_MV_COLS))
        _upd = ", ".join(f"{c} = VALUES({c})" for c in _MV_COLS if c not in ("manhole_name", "inspect_date"))
        cursor.execute(
            f"INSERT INTO manhole_visual ({_cols}) VALUES ({_ph}) ON DUPLICATE KEY UPDATE {_upd}",
            tuple(data.get(c) for c in _MV_COLS),
        )
        conn.commit()
        conn.close()
        return True
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return False


def load_manhole_visual(manhole_name: str) -> dict:
    """Most recent visual sheet for a manhole, or {} if none."""
    conn = get_connection()
    if not conn:
        return {}
    try:
        cursor = _dict_cursor(conn)
        cursor.execute(
            "SELECT * FROM manhole_visual WHERE manhole_name = %s "
            "ORDER BY inspect_date DESC, id DESC LIMIT 1",
            (manhole_name,),
        )
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else {}
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return {}


def _worst_status(*statuses):
    rank = {"Abnormal": 2, "Monitor": 1, "Normal": 0}
    return max(statuses, key=lambda s: rank.get(s, 0))


def _compute_trend(rows: list) -> dict:
    THRESHOLD = 0.10
    by_phase = defaultdict(list)
    for row in rows:
        phase, _date, n_total, n_ab, n_mo = row[0], row[1], row[2], row[3], row[4]
        rate = (n_ab + 0.5 * n_mo) / n_total if n_total > 0 else 0.0
        by_phase[phase].append(rate)
    result = {}
    for ph in ("A", "B", "C"):
        rates = by_phase.get(ph, [])
        if len(rates) < 2:
            result[ph] = "→"
            continue
        delta = rates[0] - rates[1]
        if delta < -THRESHOLD:
            result[ph] = "↑"
        elif delta > THRESHOLD:
            result[ph] = "↓"
        else:
            result[ph] = "→"
    return result


_STATUS_COLS = (
    "ir_status_a", "ir_status_b", "ir_status_c",
    "pd_status_a", "pd_status_b", "pd_status_c",
    "current_a",   "current_b",   "current_c",
    "visual_jacket_a", "visual_jacket_b", "visual_jacket_c",
    "visual_joint_a",  "visual_joint_b",  "visual_joint_c",
    "link_box_a",  "link_box_b",  "link_box_c",
)


def get_phase_trend() -> dict:
    """
    Returns {'A': arrow, 'B': arrow, 'C': arrow} where arrow in {'↑','↓','→'}.
    Compares the weighted defect rate for each feeder phase between the two
    most recent distinct inspection dates. Falls back to '→' for all phases
    when there are fewer than two dates or no DB connection.
    """
    conn = get_connection()
    if not conn:
        return {"A": "→", "B": "→", "C": "→"}
    try:
        cursor = _plain_cursor(conn)

        cursor.execute(
            "SELECT DISTINCT inspect_date FROM inspections "
            "ORDER BY inspect_date DESC LIMIT 2"
        )
        dates = [r[0] for r in cursor.fetchall()]
        if len(dates) < 2:
            return {"A": "→", "B": "→", "C": "→"}

        ab_cond = " OR ".join(
            f"IFNULL({c},'Normal') = 'Abnormal'" for c in _STATUS_COLS
        )
        mo_cond = " OR ".join(
            f"IFNULL({c},'Normal') = 'Monitor'"  for c in _STATUS_COLS
        )
        placeholders = ", ".join(["%s"] * len(dates))
        query = f"""
            SELECT
                m.phase,
                i.inspect_date,
                COUNT(*)                                    AS n_total,
                SUM(CASE WHEN {ab_cond} THEN 1 ELSE 0 END) AS n_abnormal,
                SUM(CASE WHEN NOT ({ab_cond})
                              AND ({mo_cond}) THEN 1 ELSE 0 END) AS n_monitor
            FROM inspections i
            JOIN manholes m ON i.manhole_name = m.name
            WHERE i.inspect_date IN ({placeholders})
              AND m.phase IN ('A','B','C')
            GROUP BY m.phase, i.inspect_date
            ORDER BY m.phase, i.inspect_date DESC
        """
        cursor.execute(query, dates)
        rows = cursor.fetchall()
        return _compute_trend(rows)
    except Exception:
        return {"A": "→", "B": "→", "C": "→"}
    finally:
        try:
            conn.close()
        except Exception:
            pass


def save_inspection(data: dict) -> bool:
    conn = get_connection()
    if not conn:
        return False
    # Compute per-type overall from per-phase values (use old single field as fallback)
    def _ph(base, sfx):
        v = data.get(f"{base}_{sfx}", "Normal")
        return v if v in ("Normal","Monitor","Abnormal") else "Normal"
    ir_status_a  = _ph("ir_status",  "a"); ir_status_b  = _ph("ir_status",  "b"); ir_status_c  = _ph("ir_status",  "c")
    pd_status_a  = _ph("pd_status",  "a"); pd_status_b  = _ph("pd_status",  "b"); pd_status_c  = _ph("pd_status",  "c")
    link_box_a   = _ph("link_box",   "a"); link_box_b   = _ph("link_box",   "b"); link_box_c   = _ph("link_box",   "c")
    current_a    = _ph("current",    "a"); current_b    = _ph("current",    "b"); current_c    = _ph("current",    "c")
    # Aggregate single-value fields as worst-of-3 (kept for backward compatibility)
    ir_status_ov  = _worst_status(ir_status_a,  ir_status_b,  ir_status_c)
    pd_status_ov  = _worst_status(pd_status_a,  pd_status_b,  pd_status_c)
    link_box_ov   = _worst_status(link_box_a,   link_box_b,   link_box_c)
    current_ov    = _worst_status(current_a,    current_b,    current_c)
    overall = _worst_status(
        data.get("visual_jacket_a", "Normal"), data.get("visual_jacket_b", "Normal"), data.get("visual_jacket_c", "Normal"),
        data.get("visual_joint_a",  "Normal"), data.get("visual_joint_b",  "Normal"), data.get("visual_joint_c",  "Normal"),
        data.get("visual_shield_a", "Normal"), data.get("visual_shield_b", "Normal"), data.get("visual_shield_c", "Normal"),
        ir_status_a, ir_status_b, ir_status_c,
        pd_status_a, pd_status_b, pd_status_c,
        link_box_a,  link_box_b,  link_box_c,
        current_a,   current_b,   current_c,
    )
    cursor = _dict_cursor(conn)
    _mh_name = data.get("manhole_name")
    _vals = (
        data.get("zone"), data.get("manhole_location"),
        data.get("cable_code"), data.get("cable_type"), data.get("cable_mfg"),
        data.get("cross_section"), data.get("mfg_year"), data.get("inspect_date"),
        data.get("ambient_temp"), data.get("humidity"), data.get("joint_type"),
        link_box_ov,
        data.get("visual_jacket_a"), data.get("visual_jacket_b"), data.get("visual_jacket_c"),
        ir_status_ov, pd_status_ov, current_ov, overall,
        data.get("feeder_name") or None,
        data.get("latitude", 0.0), data.get("longitude", 0.0),
        data.get("ir_value") or None,
        data.get("pd_value") or None,
        data.get("tan_delta") or None,
        data.get("ir_json") or None,
        data.get("pd_json") or None,
        data.get("current_json") or None,
        data.get("shield_json") or None,
        data.get("visual_joint_a") or "Normal",
        data.get("visual_joint_b") or "Normal",
        data.get("visual_joint_c") or "Normal",
        data.get("visual_shield_a") or "Normal",
        data.get("visual_shield_b") or "Normal",
        data.get("visual_shield_c") or "Normal",
        ir_status_a,  ir_status_b,  ir_status_c,
        pd_status_a,  pd_status_b,  pd_status_c,
        link_box_a,   link_box_b,   link_box_c,
        current_a,    current_b,    current_c,
        data.get("note_splicing") or None,
        data.get("note_link_box") or None,
        data.get("note_visual") or None,
        data.get("note_current") or None,
        data.get("note_ir") or None,
        data.get("note_pd") or None,
    )
    # Deduplicate by (manhole_name, inspect_date): same manhole+date updates in place,
    # a new date inserts a new row (honors the uq_manhole_date key, enables multi-date history).
    cursor.execute(
        "SELECT id FROM inspections WHERE manhole_name=%s AND inspect_date=%s ORDER BY id DESC LIMIT 1",
        (_mh_name, data.get("inspect_date")))
    _existing_row = cursor.fetchone()
    _existing_id: int = int(_existing_row["id"]) if _existing_row else 0
    if _existing_id:
        cursor.execute("""
            UPDATE inspections SET
                zone=%s, manhole_location=%s, cable_code=%s, cable_type=%s,
                cable_mfg=%s, cross_section=%s, mfg_year=%s, inspect_date=%s,
                ambient_temp=%s, humidity=%s, joint_type=%s, link_box_status=%s,
                visual_jacket_a=%s, visual_jacket_b=%s, visual_jacket_c=%s,
                ir_status=%s, pd_status=%s, current_status=%s, overall_status=%s,
                feeder_name=COALESCE(%s, feeder_name),
                latitude=%s, longitude=%s,
                ir_value=COALESCE(%s, ir_value), pd_value=COALESCE(%s, pd_value),
                tan_delta=COALESCE(%s, tan_delta),
                ir_json=COALESCE(%s, ir_json), pd_json=COALESCE(%s, pd_json),
                current_json=COALESCE(%s, current_json), shield_json=COALESCE(%s, shield_json),
                visual_joint_a=%s, visual_joint_b=%s, visual_joint_c=%s,
                visual_shield_a=%s, visual_shield_b=%s, visual_shield_c=%s,
                ir_status_a=%s, ir_status_b=%s, ir_status_c=%s,
                pd_status_a=%s, pd_status_b=%s, pd_status_c=%s,
                link_box_a=%s,  link_box_b=%s,  link_box_c=%s,
                current_a=%s,   current_b=%s,   current_c=%s,
                note_splicing=%s, note_link_box=%s, note_visual=%s,
                note_current=%s, note_ir=%s, note_pd=%s
            WHERE id=%s
        """, _vals + (_existing_id,))
    else:
        cursor.execute("""
            INSERT INTO inspections (
                manhole_name, zone, manhole_location, cable_code, cable_type,
                cable_mfg, cross_section, mfg_year, inspect_date, ambient_temp,
                humidity, joint_type, link_box_status, visual_jacket_a,
                visual_jacket_b, visual_jacket_c, ir_status, pd_status,
                current_status, overall_status, feeder_name, latitude, longitude,
                ir_value, pd_value, tan_delta, ir_json, pd_json, current_json, shield_json,
                visual_joint_a, visual_joint_b, visual_joint_c,
                visual_shield_a, visual_shield_b, visual_shield_c,
                ir_status_a, ir_status_b, ir_status_c,
                pd_status_a, pd_status_b, pd_status_c,
                link_box_a,  link_box_b,  link_box_c,
                current_a,   current_b,   current_c,
                note_splicing, note_link_box, note_visual,
                note_current, note_ir, note_pd
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (_mh_name,) + _vals)
    has_joint = int(data.get("has_joint") or 0)
    cursor.execute("""
        INSERT INTO manholes (name, zone, feeder_name, phase, latitude, longitude, status, last_inspected, has_joint,
                              voltage_class, redundancy, load_factor)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            zone = VALUES(zone),
            feeder_name = COALESCE(VALUES(feeder_name), manholes.feeder_name),
            phase = COALESCE(VALUES(phase), manholes.phase),
            latitude = CASE WHEN VALUES(latitude) != 0 THEN VALUES(latitude) ELSE manholes.latitude END,
            longitude = CASE WHEN VALUES(longitude) != 0 THEN VALUES(longitude) ELSE manholes.longitude END,
            status = VALUES(status),
            last_inspected = VALUES(last_inspected),
            has_joint = VALUES(has_joint),
            voltage_class = COALESCE(VALUES(voltage_class), manholes.voltage_class),
            redundancy = COALESCE(VALUES(redundancy), manholes.redundancy),
            load_factor = COALESCE(VALUES(load_factor), manholes.load_factor)
    """, (data.get("manhole_name"), data.get("zone"),
          data.get("feeder_name") or None,
          data.get("phase") or None,
          data.get("latitude", 0.0), data.get("longitude", 0.0),
          overall, data.get("inspect_date"), has_joint,
          data.get("voltage_class") or None,
          data.get("redundancy") or None,
          data.get("load_factor")))
    conn.commit()
    conn.close()
    return True


def list_inspections():
    conn = get_connection()
    if not conn:
        return []
    cursor = _plain_cursor(conn)
    cursor.execute("""
        SELECT i.id, CONCAT(IFNULL(i.zone,''), ' | ', IFNULL(i.manhole_name,''), ' | ', IFNULL(CAST(i.inspect_date AS CHAR),''))
        FROM inspections i
        INNER JOIN (SELECT manhole_name, MAX(id) AS mid FROM inspections GROUP BY manhole_name) l
          ON i.manhole_name = l.manhole_name AND i.id = l.mid
        ORDER BY i.created_at DESC LIMIT 100
    """)
    rows = cursor.fetchall()
    conn.close()
    return rows


def load_inspection(inspection_id: int) -> dict:
    conn = get_connection()
    if not conn:
        return {}
    cursor = _dict_cursor(conn)
    cursor.execute("SELECT * FROM inspections WHERE id = %s", (inspection_id,))
    row = cursor.fetchone()
    conn.close()
    return row or {}


def get_manholes_df(zone: str = None) -> pd.DataFrame:
    conn = get_connection()
    if not conn:
        return pd.DataFrame()
    try:
        query = """SELECT name AS `Name`, zone AS `Zone`,
                          IFNULL(feeder_name, '') AS `Feeder`,
                          IFNULL(phase, '') AS `Phase`,
                          latitude AS `Latitude`, longitude AS `Longitude`,
                          status AS `Status`,
                          IFNULL(CAST(last_inspected AS CHAR), '') AS `Last Inspected`,
                          IFNULL(health_score, 0.0) AS `Health Score`,
                          IFNULL(has_joint, 0) AS `Has Joint`
                   FROM manholes"""
        params = []
        if zone and zone != "All Zones":
            from zone_data import FEEDERS
            if zone in FEEDERS:
                query += " WHERE feeder_name = %s"
            else:
                query += " WHERE zone = %s"
            params.append(zone)
        cursor = _dict_cursor(conn)
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        return pd.DataFrame(rows) if rows else pd.DataFrame()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return pd.DataFrame()


def delete_manhole(name: str) -> bool:
    conn = get_connection()
    if not conn:
        return False
    cursor = _plain_cursor(conn)
    cursor.execute("DELETE FROM inspections WHERE manhole_name = %s", (name,))
    cursor.execute("DELETE FROM manholes WHERE name = %s", (name,))
    conn.commit()
    conn.close()
    return True


def delete_inspection(inspection_id: int) -> bool:
    conn = get_connection()
    if not conn:
        return False
    cursor = _plain_cursor(conn)
    cursor.execute("DELETE FROM inspections WHERE id = %s", (inspection_id,))
    conn.commit()
    conn.close()
    return True


def _sanitize_sql_value(v):
    """NaN/NaT -> None, numpy scalars -> native Python types, so values from
    an edited DataFrame are safe to pass to a mysql-connector execute()."""
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        return v.item()
    return v


def update_inspection_raw(row: dict) -> bool:
    """Generic column-by-column UPDATE of an existing inspections row by id.

    Accepts any subset of inspections columns (typically a full row from
    get_inspections_df()) and writes back whichever of them are present.
    'id' and 'created_at' are identity/audit fields and are never written,
    even if present in row. Returns False if row has no usable 'id'.
    """
    _id = row.get("id")
    if _id is None or (isinstance(_id, float) and pd.isna(_id)):
        return False
    cols = [k for k in row.keys() if k not in ("id", "created_at")]
    if not cols:
        return False
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = _plain_cursor(conn)
        set_clause = ", ".join(f"{c}=%s" for c in cols)
        vals = [_sanitize_sql_value(row[c]) for c in cols]
        cursor.execute(f"UPDATE inspections SET {set_clause} WHERE id=%s", vals + [int(_id)])
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def upsert_manhole(row: dict) -> bool:
    conn = get_connection()
    if not conn:
        return False
    has_joint = int(row.get("Has Joint") or row.get("has_joint") or 0)
    last_insp = row.get("Last Inspected") or row.get("last_inspected") or None
    health = row.get("Health Score") or row.get("health_score") or None
    if health is not None:
        try:
            health = float(health)
        except (ValueError, TypeError):
            health = None
    cursor = _plain_cursor(conn)
    phase_val = row.get("Phase") or row.get("phase") or None
    feeder_val = row.get("Feeder") or row.get("feeder_name") or None
    vc_val = row.get("Voltage Class") or row.get("voltage_class") or None
    red_val = row.get("Redundancy") or row.get("redundancy") or None
    lf_val = row.get("Load Factor") if row.get("Load Factor") is not None else row.get("load_factor")
    try:
        lf_val = float(lf_val) if lf_val is not None and lf_val != "" else None
    except (ValueError, TypeError):
        lf_val = None
    cursor.execute("""
        INSERT INTO manholes (name, zone, feeder_name, phase, latitude, longitude, status, has_joint,
                              last_inspected, health_score, voltage_class, redundancy, load_factor)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            zone = VALUES(zone),
            feeder_name = COALESCE(VALUES(feeder_name), manholes.feeder_name),
            phase = COALESCE(VALUES(phase), manholes.phase),
            latitude = VALUES(latitude),
            longitude = VALUES(longitude),
            status = VALUES(status),
            has_joint = VALUES(has_joint),
            last_inspected = COALESCE(VALUES(last_inspected), manholes.last_inspected),
            health_score = COALESCE(VALUES(health_score), manholes.health_score),
            voltage_class = COALESCE(VALUES(voltage_class), manholes.voltage_class),
            redundancy = COALESCE(VALUES(redundancy), manholes.redundancy),
            load_factor = COALESCE(VALUES(load_factor), manholes.load_factor)
    """, (
        row.get("Name"), row.get("Zone"), feeder_val, phase_val,
        row.get("Latitude", 0.0), row.get("Longitude", 0.0),
        row.get("Status", "Normal"), has_joint,
        last_insp, health, vc_val, red_val, lf_val,
    ))
    conn.commit()
    conn.close()
    return True


def get_manholes_full_df() -> pd.DataFrame:
    """All manhole columns (incl. voltage_class / redundancy / load_factor) for the Edit Data page."""
    conn = get_connection()
    if not conn:
        return pd.DataFrame()
    try:
        cursor = _dict_cursor(conn)
        cursor.execute("""
            SELECT name AS `Name`, zone AS `Zone`, IFNULL(feeder_name, '') AS `Feeder`,
                   IFNULL(phase, '') AS `Phase`, latitude AS `Latitude`, longitude AS `Longitude`,
                   status AS `Status`, IFNULL(CAST(last_inspected AS CHAR), '') AS `Last Inspected`,
                   IFNULL(health_score, 0.0) AS `Health Score`, IFNULL(has_joint, 0) AS `Has Joint`,
                   IFNULL(voltage_class, 'MV') AS `Voltage Class`,
                   IFNULL(redundancy, 'partial') AS `Redundancy`,
                   IFNULL(load_factor, 0.5) AS `Load Factor`
            FROM manholes ORDER BY name
        """)
        rows = cursor.fetchall()
        conn.close()
        return pd.DataFrame(rows) if rows else pd.DataFrame()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return pd.DataFrame()


def get_inspections_df() -> pd.DataFrame:
    """All inspection records (every column the Inspection Sheet saves) for the Edit Data table."""
    conn = get_connection()
    if not conn:
        return pd.DataFrame()
    try:
        cursor = _dict_cursor(conn)
        cursor.execute("SELECT * FROM inspections ORDER BY manhole_name, inspect_date")
        rows = cursor.fetchall()
        conn.close()
        return pd.DataFrame(rows) if rows else pd.DataFrame()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return pd.DataFrame()


def get_all_manhole_issues() -> dict:
    """Return {manhole_name: [(label, status), ...]} of Monitor/Abnormal items from latest inspection."""
    conn = get_connection()
    if not conn:
        return {}
    cursor = _dict_cursor(conn)
    cursor.execute("""
        SELECT i.*
        FROM inspections i
        INNER JOIN (
            SELECT manhole_name, MAX(id) AS max_id
            FROM inspections
            GROUP BY manhole_name
        ) latest ON i.manhole_name = latest.manhole_name AND i.id = latest.max_id
    """)
    rows = cursor.fetchall()
    conn.close()

    BAD = {"Monitor", "Abnormal"}
    FIELDS = [
        ("overall_status",   "Overall Condition"),
        ("link_box_status",  "Link Box"),
        ("current_status",   "Current"),
        ("visual_jacket_a",  "Jacket A"),
        ("visual_jacket_b",  "Jacket B"),
        ("visual_jacket_c",  "Jacket C"),
        ("ir_status",        "IR Thermo"),
        ("pd_status",        "Partial Discharge"),
    ]
    result = {}
    for row in rows:
        issues = [(label, row[field]) for field, label in FIELDS if row.get(field) in BAD]
        result[row["manhole_name"]] = issues
    return result


def get_manhole_issues() -> dict:
    """Return {manhole_name: [(label, status), ...]} of Monitor/Abnormal items
    from each manhole's latest inspection, using the current per-phase status
    columns (ir_status_a/b/c, pd_status_a/b/c, link_box_a/b/c, current_a/b/c).
    Unlike get_all_manhole_issues(), which reads the legacy single-value
    status columns no longer written by the Inspection Sheet.
    """
    conn = get_connection()
    if not conn:
        return {}
    try:
        cursor = _dict_cursor(conn)
        cursor.execute("""
            SELECT i.* FROM inspections i
            INNER JOIN (
                SELECT manhole_name, MAX(id) AS mid FROM inspections GROUP BY manhole_name
            ) l ON i.manhole_name = l.manhole_name AND i.id = l.mid
        """)
        rows = cursor.fetchall()
        BAD = {"Monitor", "Abnormal"}
        FIELDS = [
            ("overall_status", "Overall Condition"),
            ("ir_status_a", "IR-A"), ("ir_status_b", "IR-B"), ("ir_status_c", "IR-C"),
            ("pd_status_a", "PD-A"), ("pd_status_b", "PD-B"), ("pd_status_c", "PD-C"),
            ("link_box_a", "LBox-A"), ("link_box_b", "LBox-B"), ("link_box_c", "LBox-C"),
            ("current_a", "Cur-A"), ("current_b", "Cur-B"), ("current_c", "Cur-C"),
            ("visual_jacket_a", "Jacket A"), ("visual_jacket_b", "Jacket B"), ("visual_jacket_c", "Jacket C"),
        ]
        return {r["manhole_name"]: [(lbl, r[f]) for f, lbl in FIELDS if r.get(f) in BAD]
                for r in rows}
    except Exception:
        return {}
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _hi_from_row(r: dict) -> float:
    """Health Index (0-100) for one inspection row, using the standards engine.

    Continuous scoring from measured values (tan_delta %, pd_value pC by voltage
    class, ir_value MOhm) with qualitative-label fallback. Shared by the latest-
    score updater and the historical forecast so both stay in lockstep.
    """
    vc = (r.get("voltage_class") or "MV").upper()
    s_tan = hix.score_measurement("tan_delta", r.get("tan_delta"), vc)
    s_pd = hix.score_measurement("pd", r.get("pd_value"), vc)
    if s_pd is None:
        s_pd = hix.score_label(r.get("pd_status", "Normal"))
    # IR(DC) has no qualitative label. If the numeric value is absent we leave
    # the factor out of the weighted average (component_hi skips None and
    # renormalizes) rather than assuming a perfect 100, which would inflate HI
    # and hide the missing measurement.
    s_ir = hix.score_measurement("ir", r.get("ir_value"), vc)
    s_jacket = hix.score_label(_worst_status(r.get("visual_jacket_a"),
                                             r.get("visual_jacket_b"),
                                             r.get("visual_jacket_c")))
    s_thermo = hix.score_label(r.get("ir_status", "Normal"))
    s_sheath = hix.score_label(r.get("current_status", "Normal"))
    s_link = hix.score_label(r.get("link_box_status", "Normal"))
    return round(hix.component_hi([
        (s_tan, 25), (s_pd, 30), (s_ir, 15),
        (s_jacket, 10), (s_thermo, 10), (s_sheath, 5), (s_link, 5),
    ]), 1)


def update_manhole_health_scores() -> int:
    """Recompute each manhole's health_score from its latest inspection using the
    standards-grounded engine: continuous scoring from measured values
    (tan_delta %, pd_value pC by voltage class, ir_value MOhm) with qualitative
    label fallback. Returns the number of manholes updated."""
    conn = get_connection()
    if not conn:
        return 0
    cursor = _dict_cursor(conn)
    cursor.execute("""
        SELECT i.*, m.voltage_class
        FROM inspections i
        INNER JOIN (
            SELECT manhole_name, MAX(inspect_date) AS md
            FROM inspections GROUP BY manhole_name
        ) latest ON i.manhole_name = latest.manhole_name AND i.inspect_date = latest.md
        LEFT JOIN manholes m ON i.manhole_name = m.name
    """)
    rows = cursor.fetchall()

    updates = [(_hi_from_row(r), r["manhole_name"]) for r in rows]

    if not updates:
        conn.close()
        return 0
    upd = _plain_cursor(conn)
    upd.executemany("UPDATE manholes SET health_score=%s WHERE name=%s", updates)
    conn.commit()
    conn.close()
    return len(updates)


def predict_remaining_life(zone: str = None) -> list:
    """Forecast remaining serviceable life per manhole from its HI history.

    Computes a Health Index for every inspection a manhole has, fits the
    degradation trend, and projects the years until HI crosses the end-of-life
    threshold. Returns a list of dicts (one per manhole that has >= 1
    inspection), sorted soonest-failure first. Manholes with a single
    inspection are returned with label "Insufficient history" and no estimate.
    """
    conn = get_connection()
    if not conn:
        return []
    cursor = _dict_cursor(conn)
    if zone and zone != "All Zones":
        cursor.execute("""
            SELECT i.*, m.voltage_class, m.zone
            FROM inspections i LEFT JOIN manholes m ON i.manhole_name = m.name
            WHERE m.zone = %s
            ORDER BY i.manhole_name, i.inspect_date
        """, (zone,))
    else:
        cursor.execute("""
            SELECT i.*, m.voltage_class, m.zone
            FROM inspections i LEFT JOIN manholes m ON i.manhole_name = m.name
            ORDER BY i.manhole_name, i.inspect_date
        """)
    rows = cursor.fetchall()
    conn.close()

    history = defaultdict(list)
    meta = {}
    for r in rows:
        name = r.get("manhole_name")
        if not name or r.get("inspect_date") is None:
            continue
        history[name].append((r["inspect_date"], _hi_from_row(r)))
        meta[name] = r.get("zone")

    results = []
    for name, pts in history.items():
        f = hix.forecast(pts)
        results.append({
            "manhole": name,
            "zone": meta.get(name),
            "current_hi": f["current_hi"],
            "rate_per_year": f["rate_per_year"],
            "remaining_years": f["remaining_years"],
            "label": f["label"],
            "confidence": f["confidence"],
            "r_squared": f["r_squared"],
            "n_inspections": len(pts),
        })

    # Soonest predicted failure first; assets without an estimate sink to bottom.
    results.sort(key=lambda d: d["remaining_years"]
                 if d["remaining_years"] is not None else float("inf"))
    return results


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
    cursor = _dict_cursor(conn)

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
        # IR(DC) has no label; leave it out of the average when absent rather
        # than assuming a perfect 100 (which would inflate the HI).
        s_ir = hix.score_measurement("ir", r.get("ir_value"), vc)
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
        # Feeder/Bonding = standing sheath current 60 / link-box 40.
        # (No load-balance measurement exists, so it is not modelled — earlier
        # code reused the sheath score for it, which double-counted.)
        feeder_l.append(hix.component_hi([
            (s_sheath, 60), (s_link, 40)]))
        # Manhole = overall structural/visual condition (single recorded factor).
        s_overall = hix.score_label(r.get("overall_status", "Normal"))
        mh_l.append(hix.component_hi([(s_overall, 100)]))
        # Aging from mfg_year + design life by voltage class
        try:
            y = int(str(r.get("mfg_year") or "").strip()[:4])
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
        (mean(joint_l) if joint_l else 100.0),  # Joint HI (100 = no joint assets present)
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
        (f"Joint: {len(joint_l)} joint assets" if joint_l else "Joint: no joint assets (HI defaulted to 100)"),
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


def get_latest_health_scores(zone: str = None) -> dict:
    conn = get_connection()
    if not conn:
        return {}
    cursor = _dict_cursor(conn)
    if zone and zone != "All Zones":
        cursor.execute(
            "SELECT * FROM health_scores WHERE zone = %s ORDER BY assessed_date DESC, id DESC LIMIT 1",
            (zone,)
        )
    else:
        cursor.execute(
            "SELECT * FROM health_scores ORDER BY assessed_date DESC, id DESC LIMIT 1"
        )
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {}
    scores = [
        row.get("score_aging", 0.0), row.get("score_feeder", 0.0),
        row.get("score_cable", 0.0), row.get("score_joint", 0.0),
        row.get("score_manhole_col", 0.0), row.get("score_spare", 0.0),
    ]
    return {
        "scores":      scores,
        "likelihood":  [hix.likelihood(s) for s in scores],
        "consequence": [int(row.get("consequence") or 3)] * 6,
        "remarks":     [""] * 6,
        "assessed_date": str(row.get("assessed_date", "")),
        "weighted_hi": row.get("weighted_hi", 0.0),
    }


def save_health_scores(result: dict, zone: str = None, weights: list = None) -> bool:
    conn = get_connection()
    if not conn:
        return False
    scores = result.get("scores", [0.0] * 6)
    likes  = result.get("likelihood", [1] * 6)
    cons   = result.get("consequence", [1] * 6)
    w = weights if weights else [16.67] * 6
    weighted_hi = round(sum(s * wt / 100 for s, wt in zip(scores, w)), 2)
    cursor = _plain_cursor(conn)
    cursor.execute("""
        INSERT INTO health_scores
            (manhole_name, zone, assessed_date,
             score_aging, score_feeder, score_cable, score_joint, score_manhole_col, score_spare,
             likelihood, consequence, weight_mode, weighted_hi)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (
        None, zone or "All Zones", date.today(),
        scores[0], scores[1], scores[2], scores[3], scores[4], scores[5],
        likes[0], cons[0],
        "standard", weighted_hi,
    ))
    conn.commit()
    conn.close()
    return True


def get_manhole_risk_points(zone: str = None) -> list:
    """Per-manhole points for the 5x5 risk matrix, derived from the SAME
    condition Health Index as the Overview/HI headline.

    For each manhole: likelihood from its stored health_score (the documented
    sub-factor condition index) and consequence from its asset criticality
    (voltage class / redundancy / load factor). Returns a list of dicts:
    {name, zone, hi, likelihood, consequence}. This keeps the risk matrix
    consistent with the Health Index instead of a separate component model.
    """
    conn = get_connection()
    if not conn:
        return []
    cursor = _dict_cursor(conn)
    query = """SELECT name, zone, IFNULL(feeder_name, '') AS feeder,
                      IFNULL(status, 'Normal') AS status,
                      IFNULL(voltage_class, 'MV') AS voltage_class,
                      IFNULL(redundancy, 'partial') AS redundancy,
                      load_factor,
                      IFNULL(CAST(last_inspected AS CHAR), '') AS last_inspected,
                      IFNULL(health_score, 0.0) AS hs
               FROM manholes"""
    params = []
    if zone and zone != "All Zones":
        from zone_data import FEEDERS
        if zone in FEEDERS:
            query += " WHERE feeder_name = %s"
        else:
            query += " WHERE zone = %s"
        params.append(zone)
    try:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    except Exception:
        rows = []
    finally:
        conn.close()

    points = []
    for r in rows:
        hi = float(r.get("hs") or 0.0)
        points.append({
            "name": r.get("name"),
            "zone": r.get("zone"),
            "feeder": r.get("feeder") or "—",
            "status": r.get("status") or "—",
            "voltage_class": (r.get("voltage_class") or "MV").upper(),
            "last_inspected": r.get("last_inspected") or "—",
            "hi": round(hi, 1),
            "band": hix.health_band(hi),
            "likelihood": hix.likelihood(hi),
            "consequence": hix.criticality(
                voltage_class=r.get("voltage_class") or "MV",
                redundancy=r.get("redundancy") or "partial",
                load_factor=r.get("load_factor")),
        })
    return points
