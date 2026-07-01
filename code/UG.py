import streamlit as st
import streamlit.components.v1 as _stc
import pandas as pd
from datetime import datetime
from streamlit_folium import st_folium
import folium
from folium.plugins import MarkerCluster
import sys, os, base64, math, re, json
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Page configuration MUST be the first Streamlit command executed
st.set_page_config(page_title="GPSC Systems", layout="wide")

sys.path.insert(0, os.path.dirname(__file__))
import importlib
import db
importlib.reload(db)
import zone_data

_ALL_ZONES = [f"Zone {i}" for i in range(1, 10)]


def _mh_popup_html(name, has_joint, status, zone, feeder, last_insp, health, issues):
    """Build the manhole map-popup HTML, shared by the Overview mini-map and the
    GPS Mapping map so the two never drift.

    `issues` is a list of (label, status) Monitor/Abnormal items from
    db.get_manhole_issues(); any parameter/phase not present is shown as Normal.
    Renders: title + status pill, info rows with icons, a colour-coded health
    bar, a full A/B/C phase-condition matrix (all 5 parameters, with a N/M/AB
    legend), and an Issue section that is always shown.
    """
    issues = list(issues or [])
    _SC    = {"Normal": "#27ae60", "Monitor": "#f39c12", "Abnormal": "#e74c3c"}
    _SICON = {"Normal": "✔", "Monitor": "❗", "Abnormal": "✖"}
    badge  = _SC.get(status, "#27ae60")
    txt    = "#000" if status == "Monitor" else "#fff"
    joint  = ('<span style="background:#8e44ad;color:#fff;padding:1px 7px;border-radius:10px;'
              'font-size:9.5px;font-weight:700;margin-left:6px;vertical-align:middle;letter-spacing:.3px;">JOINT</span>'
              ) if has_joint else ""

    try:
        h = float(health)
    except Exception:
        h = 0.0
    hcol = "#27ae60" if h >= 70 else ("#f39c12" if h >= 50 else "#e74c3c")

    # ── Phase-condition matrix (built from issues; missing phase = Normal) ──
    _I2P = {
        "IR-A": ("IR", "A"), "IR-B": ("IR", "B"), "IR-C": ("IR", "C"),
        "PD-A": ("PD", "A"), "PD-B": ("PD", "B"), "PD-C": ("PD", "C"),
        "LBox-A": ("Link Box", "A"), "LBox-B": ("Link Box", "B"), "LBox-C": ("Link Box", "C"),
        "Cur-A": ("Current", "A"), "Cur-B": ("Current", "B"), "Cur-C": ("Current", "C"),
        "Jacket A": ("Jacket", "A"), "Jacket B": ("Jacket", "B"), "Jacket C": ("Jacket", "C"),
    }
    _ABB   = {"Normal": "N", "Monitor": "M", "Abnormal": "AB"}
    _PFULL = {"IR": "Insulation Resistance", "PD": "Partial Discharge",
              "Link Box": "Link-box bonding", "Current": "Sheath / bonding current",
              "Jacket": "Outer jacket (visual)"}
    _phm = {}
    for _l, _v in issues:
        _m = _I2P.get(_l)
        if _m:
            _phm.setdefault(_m[0], {})[_m[1]] = _v
    _rows = ""
    for _par in ["IR", "PD", "Link Box", "Current", "Jacket"]:
        _rd = _phm.get(_par) or {}
        _cells = ""
        for _ph in ("A", "B", "C"):
            _st = _rd.get(_ph, "Normal")
            _cc = _SC[_st]; _tc = "#000" if _st == "Monitor" else "#fff"
            _cells += (f'<td style="text-align:center;background:{_cc};color:{_tc};font-size:10px;'
                       f'font-weight:700;padding:4px 6px;border:2px solid #fff;border-radius:3px;">{_ABB[_st]}</td>')
        _rows += (f'<tr><td title="{_PFULL[_par]}" style="padding:3px 6px;font-size:11px;font-weight:600;'
                  f'color:#444;cursor:help;">{_par}</td>{_cells}</tr>')
    _legend = (
        '<div style="margin-top:6px;font-size:9.5px;color:#888;display:flex;gap:10px;flex-wrap:wrap;">'
        '<span><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:#27ae60;'
        'margin-right:3px;vertical-align:middle;"></span>N = Normal</span>'
        '<span><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:#f39c12;'
        'margin-right:3px;vertical-align:middle;"></span>M = Monitor</span>'
        '<span><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:#e74c3c;'
        'margin-right:3px;vertical-align:middle;"></span>AB = Abnormal</span></div>'
    )
    _matrix = (
        '<div style="margin-top:9px;padding-top:7px;border-top:1px solid #eee;">'
        '<div style="font-size:11px;font-weight:700;color:#555;margin-bottom:4px;">🔬 Phase Condition</div>'
        '<table style="border-collapse:separate;border-spacing:2px;width:100%;">'
        '<thead><tr>'
        '<th style="text-align:left;padding:2px 6px;font-size:11px;font-weight:700;color:#888;">Phase :</th>'
        '<th style="text-align:center;padding:2px 6px;font-size:11px;font-weight:700;color:#888;">A</th>'
        '<th style="text-align:center;padding:2px 6px;font-size:11px;font-weight:700;color:#888;">B</th>'
        '<th style="text-align:center;padding:2px 6px;font-size:11px;font-weight:700;color:#888;">C</th>'
        f'</tr></thead><tbody>{_rows}</tbody></table>{_legend}</div>'
    )

    # ── Issue section (always shown) ──
    _items = sorted([(l, s) for l, s in issues if l != "Overall Condition"],
                    key=lambda x: 0 if x[1] == "Abnormal" else 1)
    if _items:
        _inames = "".join(
            f'<div style="font-size:11px;color:{"#dc3545" if s=="Abnormal" else "#e67e22"};">'
            f'<span style="margin-right:5px;">{"🔴" if s=="Abnormal" else "🟠"}</span>{l}</div>'
            for l, s in _items
        )
        _ihdr = '<span style="color:#dc3545;">⚠ Issues</span>'
    else:
        _inames = '<div style="font-size:11px;color:#27ae60;">✔ No abnormal or monitored parameters</div>'
        _ihdr = '<span style="color:#27ae60;">Issues</span>'
    _issue_html = (
        '<div style="margin-top:9px;padding-top:7px;border-top:1px solid #eee;">'
        f'<div style="font-size:11px;font-weight:700;margin-bottom:3px;">{_ihdr}</div>{_inames}</div>'
    )

    return (
        f'<div style="font-family:Segoe UI,Roboto,Helvetica,sans-serif;min-width:240px;padding:2px 4px 4px;">'
        f'<div style="font-size:15px;font-weight:700;color:#222;">{name}{joint}</div>'
        f'<div style="margin:6px 0 9px;"><span style="background:{badge};color:{txt};padding:3px 11px;'
        f'border-radius:12px;font-size:11px;font-weight:600;">{_SICON.get(status, "")} {status}</span></div>'
        f'<div style="font-size:12px;line-height:1.95;color:#333;">'
        f'<div>📍 <b>Zone:</b> {zone}</div>'
        f'<div>🔌 <b>Feeder:</b> {feeder}</div>'
        f'<div>📅 <b>Last Inspected:</b> {last_insp}</div>'
        f'</div>'
        f'<div style="margin-top:8px;">'
        f'<div style="font-size:12px;color:#333;overflow:hidden;"><b>❤ Overall Health</b>'
        f'<span style="float:right;font-weight:700;color:{hcol};">{h:.1f}%</span></div>'
        f'<div style="background:#eceff1;border-radius:6px;height:8px;margin-top:4px;overflow:hidden;">'
        f'<div style="width:{max(0.0, min(100.0, h)):.0f}%;height:100%;background:{hcol};border-radius:6px;"></div>'
        f'</div></div>'
        f'{_matrix}'
        f'{_issue_html}'
        f'</div>'
    )


@st.dialog("Route Map Settings")
def _map_settings_dialog():
    # Load saved prefs only on first render of this dialog open.
    # On widget interaction rerenders, skip so user changes are preserved.
    if not st.session_state.get("_dlg_prefs_loaded"):
        if db.is_connected():
            _dlg_prefs = db.get_map_prefs()
            if _dlg_prefs:
                st.session_state["map_show_icons"]     = bool(_dlg_prefs.get("show_icons",    True))
                st.session_state["map_show_zone_labels"]    = bool(_dlg_prefs.get("show_labels",   True))
                st.session_state["map_filter_normal"]  = bool(_dlg_prefs.get("filter_normal", True))
                st.session_state["map_filter_monitor"] = bool(_dlg_prefs.get("filter_monitor",True))
                st.session_state["map_filter_abnormal"]  = bool(_dlg_prefs.get("filter_abnorm", True))
                _z = _dlg_prefs.get("zones", "")
                _zl = [z for z in _z.split(",") if z]
                st.session_state["zone_multiselect"] = _zl if _zl else _ALL_ZONES[:]
        st.session_state["_dlg_prefs_loaded"] = True

    st.markdown("""<style>
    div[data-testid="stDialog"]>div{display:flex!important;align-items:center!important;justify-content:center!important}
    div[data-testid="stDialog"] div[role="dialog"]{width:min(800px,92vw)!important;max-width:92vw!important;height:auto!important;max-height:90vh!important;overflow:auto!important;margin:auto!important;position:relative!important;top:unset!important;left:unset!important;transform:none!important}
    div[data-testid="stDialog"] div[role="dialog"]>div:last-child{padding:6px 16px 10px!important;gap:0!important}
    div[data-testid="stDialog"] div[data-testid="stVerticalBlock"]{gap:4px!important}
    div[data-testid="stDialog"] div[data-testid="stVerticalBlock"]>div{padding-bottom:0!important;margin-bottom:0!important}
    div[data-testid="stDialog"] span[data-baseweb="tag"]{font-size:10px!important;padding:0 4px!important;height:20px!important;line-height:20px!important}
    div[data-testid="stDialog"] span[data-baseweb="tag"] span{font-size:10px!important}
    div[data-testid="stDialog"] input{font-size:11px!important;padding:4px 8px!important;height:30px!important}
    div[data-testid="stDialog"] div[data-baseweb="input"]{min-height:30px!important}
    div[data-testid="stDialog"] button{font-size:11px!important;padding:2px 8px!important;height:30px!important;min-height:30px!important}
    div[data-testid="stDialog"] div[data-baseweb="select"]{min-height:30px!important}
    div[data-testid="stDialog"] div[data-baseweb="select"]>div{min-height:30px!important;padding:2px 4px!important}
    div[data-testid="stDialog"] label{font-size:11px!important}
    div[data-testid="stDialog"] div[data-testid="stCheckbox"]{margin-bottom:0!important;padding:0!important}
    div[data-testid="stDialog"] div[data-testid="stHorizontalBlock"]{gap:6px!important}
    </style>""", unsafe_allow_html=True)

    _za, _zb, _zc = st.columns([1, 1, 6])
    with _za:
        if st.button("All", key="dlg_zone_all", use_container_width=True):
            st.session_state["zone_multiselect"] = _ALL_ZONES[:]
            _persist_map_prefs()
            st.rerun()
    with _zb:
        if st.button("Clear", key="dlg_zone_clear", use_container_width=True):
            st.session_state["zone_multiselect"] = []
            _persist_map_prefs()
            st.rerun()
    with _zc:
        st.multiselect("Zones", options=_ALL_ZONES,
                       default=st.session_state.get("zone_multiselect", _ALL_ZONES[:]),
                       key="zone_multiselect",
                       label_visibility="collapsed", on_change=_persist_map_prefs)

    _mh_opts = st.session_state.get("ov_all_mh_names", [])
    st.selectbox("", options=_mh_opts, index=None, placeholder="🔍 Find manhole by name...",
                 key="map_search_name", label_visibility="collapsed")

    _c1, _c2, _c3, _c4, _c5, _cap = st.columns([2, 2, 2, 2, 2, 2])
    with _c1: st.checkbox("Show icons",   key="map_show_icons", on_change=_persist_map_prefs)
    with _c2: st.checkbox("Show labels",  key="map_show_zone_labels", on_change=_persist_map_prefs)
    with _c3: st.checkbox("🟢 Normal",    key="map_filter_normal", on_change=_persist_map_prefs)
    with _c4: st.checkbox("🟠 Monitor",   key="map_filter_monitor", on_change=_persist_map_prefs)
    with _c5: st.checkbox("🔴 Abnormal",  key="map_filter_abnormal", on_change=_persist_map_prefs)
    with _cap:
        st.write("")
        if st.button("Apply", type="primary", use_container_width=True, key="dlg_apply"):
            if db.is_connected():
                db.save_map_prefs({
                    "show_icons": st.session_state.get("map_show_icons", True),
                    "show_labels": st.session_state.get("map_show_zone_labels", True),
                    "filter_normal": st.session_state.get("map_filter_normal", True),
                    "filter_monitor": st.session_state.get("map_filter_monitor", True),
                    "filter_abnorm": st.session_state.get("map_filter_abnormal", True),
                    "zones": ",".join(st.session_state.get("zone_multiselect", _ALL_ZONES))
                })
            st.rerun()


@st.dialog("Edit GPS Data", width="large")
def _ov_edit_dialog():
    _db_ok = db.is_connected()
    _df = db.get_manholes_df() if _db_ok else zone_data.get_default_manholes_df()
    _zone_opts = zone_data.get_zone_names()[1:]

    edited_df = st.data_editor(
        _df,
        column_config={
            "Name":           st.column_config.TextColumn("Asset Name", required=True),
            "Zone":           st.column_config.SelectboxColumn("Zone", options=_zone_opts),
            "Feeder":         st.column_config.TextColumn("Feeder"),
            "Latitude":       st.column_config.NumberColumn("Latitude",  format="%.6f", required=True),
            "Longitude":      st.column_config.NumberColumn("Longitude", format="%.6f", required=True),
            "Status":         st.column_config.SelectboxColumn("Status", options=["Normal", "Monitor", "Abnormal"]),
            "Last Inspected": st.column_config.TextColumn("Last Inspected"),
            "Health Score":   st.column_config.NumberColumn("Score", format="%.1f%%"),
        },
        num_rows="dynamic",
        hide_index=True,
        use_container_width=True,
        key="dlg_gps_editor",
        height=350,
    )

    _sa, _sb = st.columns([1, 1])
    with _sa:
        if st.button("Save to DB", type="primary", use_container_width=True, key="dlg_gps_save"):
            if _db_ok:
                _orig = set(_df["Name"].dropna().tolist()) if "Name" in _df.columns else set()
                _new  = set(edited_df["Name"].dropna().tolist()) if "Name" in edited_df.columns else set()
                for _n in (_orig - _new):
                    db.delete_manhole(_n)
                for _, _row in edited_df.iterrows():
                    if _row.get("Name"):
                        db.upsert_manhole(_row.to_dict())
                st.session_state["ov_save_msg"] = f"Saved. {len(_orig - _new)} deleted, {len(edited_df)} updated."
                st.rerun()
            else:
                st.error("Connect MySQL to save changes permanently.")
    with _sb:
        if st.button("Cancel", use_container_width=True, key="dlg_gps_cancel"):
            st.rerun()


def _persist_map_prefs():
    """Save the current map filter/display settings so the last setting is remembered."""
    try:
        if db.is_connected():
            _zsel = st.session_state.get("zone_multiselect") or _ALL_ZONES
            db.save_map_prefs({
                "show_icons":     st.session_state.get("map_show_icons", True),
                "show_labels":    st.session_state.get("map_show_zone_labels", True),
                "filter_normal":  st.session_state.get("map_filter_normal", True),
                "filter_monitor": st.session_state.get("map_filter_monitor", True),
                "filter_abnorm":  st.session_state.get("map_filter_abnormal", True),
                "zones": ",".join(_zsel),
            })
    except Exception:
        pass


def _b64_img(path, size=22):
    try:
        with open(path, "rb") as f:
            _d = base64.b64encode(f.read()).decode()
        _ext = os.path.splitext(path)[1].lstrip(".")
        return f'<img src="data:image/{_ext};base64,{_d}" width="{size}" height="{size}" style="display:block;margin:0 auto 2px;">'
    except Exception:
        return ""


st.markdown("""
<style>
div.stButton > button[kind="primary"] {
    background-color: #5dade2;
    border-color: #5dade2;
    color: white;
    white-space: nowrap;
}
div.stButton > button[kind="primary"]:hover {
    background-color: #2e86c1;
    border-color: #2e86c1;
    color: white;
}
div.stButton > button[kind="primary"]:active {
    background-color: #1a5276;
    border-color: #1a5276;
}
/* Checkbox tick color only — no label background */
div[data-testid="stCheckbox"] input[type="checkbox"] {
    accent-color: #2980b9;
}
/* Smaller text inside all selectboxes */
div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-baseweb="select"] p {
    font-size: 11px !important;
}
/* Reduce internal padding so text fits in narrow columns */
div[data-baseweb="select"] > div {
    padding-left: 6px !important;
    padding-right: 2px !important;
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<style>
div[data-testid="stCheckbox"] label,
div[data-testid="stCheckbox"] label:has(input:checked) {
    background: transparent !important;
    background-color: transparent !important;
}
</style>
""", unsafe_allow_html=True)

# Initialise DB tables once per session and Load Preferences
if "db_init_done" not in st.session_state:
    db.create_tables()
    
    if db.is_connected():
        prefs = db.get_map_prefs()
        if prefs:
            st.session_state["map_show_icons"] = bool(prefs["show_icons"])
            st.session_state["map_show_zone_labels"] = bool(prefs["show_labels"])
            st.session_state["map_filter_normal"] = bool(prefs["filter_normal"])
            st.session_state["map_filter_monitor"] = bool(prefs["filter_monitor"])
            st.session_state["map_filter_abnormal"] = bool(prefs["filter_abnorm"])
            zones_val = prefs.get("zones")
            _zlist = [z for z in (zones_val or "").split(",") if z]
            st.session_state["zone_multiselect"] = _zlist if _zlist else _ALL_ZONES[:]
                
    st.session_state.db_init_done = True

# Map filter defaults (only if not loaded from DB)
for _k, _v in [("map_zones", _ALL_ZONES), ("map_mh_search", ""),
                ("map_show_icons", True), ("map_show_labels", True),
                ("map_show_normal", True), ("map_show_monitor", True),
                ("map_show_abnorm", True)]:
    if _k not in st.session_state:
        st.session_state[_k] = _v

_db_connected = db.is_connected()

# ==========================================
# NAVIGATION BAR (Sidebar)
# ==========================================
# In-page buttons request a page change by writing _nav_to; we apply it HERE,
# before the radio widget is created, because Streamlit forbids modifying a
# widget's state after it has been instantiated. This is native navigation
# (no JavaScript), so it works on iPad / iOS Safari, where the previous
# approach — synthetically clicking the radio from an iframe — is blocked.
if "_nav_to" in st.session_state:
    st.session_state["nav_page"] = st.session_state.pop("_nav_to")

with st.sidebar:
    st.title("Navigation Bar")
    page = st.radio(
        "Select Page:",
        [
            "Overview",
            "Inspection Sheet",
            "Edit Data",
            "Manhole GPS Mapping",
            "Network Topology",
            "Health Index & Risk Assessment",
            "3D Route (Sandbox)"
        ],
        key="nav_page",
    )


def _goto(target_page):
    """Request navigation to another page. The change is applied on the next
    run (above), before the sidebar radio is built. Native — works on every
    browser, including iPad / iOS Safari."""
    st.session_state["_nav_to"] = target_page
    st.rerun()

# ==========================================
# Overview Page
# ==========================================
if page == "Overview":
    st.markdown("""
    <style>
    .main .block-container{padding-top:0.3rem!important;padding-bottom:0.1rem!important;max-width:100%!important;}
    div[data-testid="stVerticalBlock"]>div{gap:0.15rem!important;}
    div[data-testid="column"]{padding:0 3px!important;}
    .ug-pdf-btn-row{display:none!important;}
    @media print{.ug-pdf-btn-row{display:flex!important;justify-content:center;}}
    @media print{
        @page{size:210mm 297mm;margin:0;}
        /* Hide all Streamlit chrome */
        header,
        [data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        [data-testid="stSidebar"],
        [data-testid="stBottom"],
        [data-testid="stAppViewBlockContainer"]>div:first-child,
        .stAppHeader,
        .ug-pdf-btn-row,
        iframe[title="components.v1.html"]{display:none!important;}
        /* Use transform (NOT zoom) so Leaflet iframe dimensions stay unchanged.
           zoom changes CSS layout → Leaflet detects resize → map re-renders wrong.
           transform is paint-only → Leaflet sees same container size → correct view. */
        html,body{
            width:794px!important;
            height:1123px!important;
            overflow:hidden!important;
            margin:0!important;
            padding:0!important;
            -webkit-print-color-adjust:exact!important;
            print-color-adjust:exact!important;
        }
        .main{padding:0!important;}
        .main .block-container{
            transform:scale(0.56)!important;
            transform-origin:top left!important;
            width:1340px!important;
            max-width:1340px!important;
            padding:4px 8px!important;
            margin:0!important;
        }
    }
    </style>""", unsafe_allow_html=True)


    _today_str = datetime.now().strftime("%d %b %Y").upper()

    # ── Data loading ────────────────────────────────────────────────
    _ov_df = db.get_manholes_df() if _db_connected else pd.DataFrame()
    _insp_data, _defects, _trend_rows = {}, [], []

    if _db_connected:
        try:
            _ov_c = db.get_connection()
            if _ov_c:
                _ov_cur = db._dict_cursor(_ov_c)
                _ov_cur.execute("""
                    SELECT i.*, m.zone AS mh_zone FROM inspections i
                    INNER JOIN (SELECT manhole_name,MAX(id) AS mid FROM inspections GROUP BY manhole_name) l
                    ON i.manhole_name=l.manhole_name AND i.id=l.mid
                    LEFT JOIN manholes m ON i.manhole_name = m.name
                """)
                # Defect-type + severity aware cause/action (grounded in the four field tests)
                _DEFECT_INFO = {
                    "ir":   {"Monitor":  ("Thermal / contact hotspot",        "IR thermography re-check"),
                             "Abnormal": ("Severe overheating / insulation",  "De-energize & investigate")},
                    "pd":   {"Monitor":  ("Partial discharge rising",         "Schedule off-line PD test"),
                             "Abnormal": ("Internal PD / water-tree",         "Off-line PD diagnosis + repair/replace")},
                    "link": {"Monitor":  ("Bonding / moisture suspected",     "Inspect & reseal link box"),
                             "Abnormal": ("Bonding fault",                    "Repair link box / bonding")},
                    "curr": {"Monitor":  ("Sheath / load imbalance",          "Check bonding & balance load"),
                             "Abnormal": ("High sheath / load current",       "Investigate bonding & loading")},
                }
                for _r in _ov_cur.fetchall():
                    _insp_data[_r["manhole_name"]] = _r
                    for _ph_s, _ph_ltr in [("a","A"),("b","B"),("c","C")]:
                        for _fld_s, _lbl_s, _dk in [
                            (f"ir_status_{_ph_s}",  f"IR-{_ph_ltr}",       "ir"),
                            (f"pd_status_{_ph_s}",  f"PD-{_ph_ltr}",       "pd"),
                            (f"link_box_{_ph_s}",   f"Link Box {_ph_ltr}", "link"),
                            (f"current_{_ph_s}",    f"Current {_ph_ltr}",  "curr"),
                        ]:
                            _sev = _r.get(_fld_s)
                            if _sev in ("Monitor","Abnormal"):
                                _cause_s, _act_s = _DEFECT_INFO[_dk][_sev]
                                _val_txt = ""
                                if _dk == "pd" and _r.get("pd_value") is not None:
                                    _val_txt = f"{float(_r['pd_value']):.0f} pC"
                                # "ir" fields are IR thermography (delta-T °C), not insulation
                                # resistance (MΩ) — ir_value stores a different measurement so
                                # omit it here to avoid showing the wrong unit.
                                _defects.append({
                                    "No": len(_defects)+1,
                                    "Phase": _ph_ltr,
                                    "Zone": _r.get("mh_zone") or _r.get("zone") or "",
                                    "Manhole": _r.get("manhole_name",""),
                                    "Issue": f"{_lbl_s} {_sev}",
                                    "Value": _val_txt,
                                    "Severity": _sev,
                                    "Cause": _cause_s,
                                    "Action": _act_s,
                                })
                # Trend: last 5 inspections per circuit (aggregated by date)
                _ov_cur.execute("""
                    SELECT COALESCE(feeder_name, zone) AS circuit,
                           inspect_date,
                           MIN(IFNULL(ir_value,
                               CASE ir_status WHEN 'Normal' THEN 20000 WHEN 'Monitor' THEN 6000 ELSE 500 END
                           )) AS ir_value,
                           MAX(IFNULL(pd_value,
                               CASE pd_status WHEN 'Normal' THEN 3.0 WHEN 'Monitor' THEN 20.0 ELSE 70.0 END
                           )) AS pd_value,
                           MAX(IFNULL(tan_delta,
                               CASE ir_status WHEN 'Normal' THEN 0.06 WHEN 'Monitor' THEN 0.15 ELSE 0.50 END
                           )) AS tan_delta
                    FROM inspections
                    GROUP BY circuit, inspect_date
                    ORDER BY circuit, inspect_date ASC
                """)
                for _tr in _ov_cur.fetchall():
                    _trend_rows.append(_tr)
                _ov_c.close()
        except Exception:
            pass

    if _ov_df.empty:
        st.markdown(f"""
        <div style="background:#1a252f;color:white;padding:7px 16px;border-radius:6px;
                    display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
          <span style="font-size:14px;font-weight:700;">UNDERGROUND CABLE ROUTE FEEDER SUMMARY – 115 kV</span>
          <span style="font-size:11px;color:#bdc3c7;">{_today_str}</span>
        </div>""", unsafe_allow_html=True)
        st.info("No manhole data available. Connect to MySQL and import inspection data.")
    else:
        # ── Computed aggregates ──────────────────────────────────────
        _total  = len(_ov_df)
        _joints = int(_ov_df["Has Joint"].sum()) if "Has Joint" in _ov_df.columns else 0
        _abnorm = int((_ov_df["Status"]=="Abnormal").sum()) if "Status" in _ov_df.columns else 0
        _monit  = int((_ov_df["Status"]=="Monitor").sum())  if "Status" in _ov_df.columns else 0
        _normal = int((_ov_df["Status"]=="Normal").sum())   if "Status" in _ov_df.columns else 0
        
        _hs_mean = _ov_df["Health Score"].mean() if "Health Score" in _ov_df.columns else 0.0
        _avg_hs = round(_hs_mean, 1) if not pd.isna(_hs_mean) else 0.0
        _hs_col = "#27ae60" if _avg_hs>=80 else ("#e67e22" if _avg_hs>=60 else "#e74c3c")

        # Route length: one physical path per feeder (or zone when no feeder),
        # using Phase A only (all phases share the same cable trench).
        # Manholes are sorted by trailing sequence number so distances follow
        # the cable route, not DB insertion order. Feeders are kept separate so
        # we never chain MH from one feeder to the next.
        _route_km = 0.0
        try:
            import math as _math
            _gc = _ov_df.copy() if "Latitude" in _ov_df.columns else pd.DataFrame()
            if not _gc.empty:
                _gc["Latitude"]  = pd.to_numeric(_gc["Latitude"],  errors="coerce")
                _gc["Longitude"] = pd.to_numeric(_gc["Longitude"], errors="coerce")
                _gc = _gc.dropna(subset=["Latitude", "Longitude"])
                _gc = _gc[(_gc["Latitude"] != 0.0) & (_gc["Longitude"] != 0.0)]
                # Group by feeder; fall back to zone when feeder is absent/blank
                _has_feeder = "Feeder" in _gc.columns and _gc["Feeder"].astype(str).str.strip().ne("").any()
                _grp_col    = "Feeder" if _has_feeder else ("Zone" if "Zone" in _gc.columns else None)
                _grp_vals   = sorted(_gc[_grp_col].dropna().unique()) if _grp_col else [None]
                for _gv in _grp_vals:
                    _gdf = _gc[_gc[_grp_col] == _gv] if _gv is not None else _gc
                    # One physical route per feeder: take Phase A rows only
                    if "Phase" in _gdf.columns:
                        for _rph in ["A", "B", "C"]:
                            _ph = _gdf[_gdf["Phase"] == _rph]
                            if not _ph.empty:
                                _gdf = _ph
                                break
                    # Sort by trailing number so distances follow cable sequence
                    if "Name" in _gdf.columns and not _gdf.empty:
                        _gdf = _gdf.assign(
                            _seq=_gdf["Name"].map(
                                lambda _n: int(re.search(r"(\d+)$", str(_n)).group(1))
                                if re.search(r"(\d+)$", str(_n)) else 0
                            )
                        ).sort_values("_seq")
                    _pts = list(zip(_gdf["Latitude"], _gdf["Longitude"]))
                    for _ia in range(len(_pts) - 1):
                        _la1, _lo1 = _pts[_ia]; _la2, _lo2 = _pts[_ia + 1]
                        _dlat = _math.radians(_la2 - _la1)
                        _dlon = _math.radians(_lo2 - _lo1)
                        _a = (_math.sin(_dlat/2)**2 +
                              _math.cos(_math.radians(_la1)) * _math.cos(_math.radians(_la2)) *
                              _math.sin(_dlon/2)**2)
                        _route_km += 6371 * 2 * _math.atan2(_math.sqrt(_a), _math.sqrt(1 - _a))
        except Exception:
            pass

        _feeders = [f for f in sorted(_ov_df["Feeder"].dropna().unique()) if f] if "Feeder" in _ov_df.columns else []
        if not _feeders and "Zone" in _ov_df.columns:
            _feeders = sorted(_ov_df["Zone"].dropna().unique())

        def _circ_df(fn):
            if "Feeder" in _ov_df.columns and fn in _ov_df["Feeder"].values:
                return _ov_df[_ov_df["Feeder"]==fn]
            return _ov_df[_ov_df["Zone"]==fn] if "Zone" in _ov_df.columns else _ov_df

        def _wst(fn, fld):
            df = _circ_df(fn)
            _names = df["Name"].tolist() if "Name" in df.columns else []
            v  = [_insp_data[n][fld] for n in _names if n in _insp_data and _insp_data[n].get(fld)]
            return "Abnormal" if "Abnormal" in v else ("Monitor" if "Monitor" in v else "Normal")

        def _sbadge(s, lbl=""):
            if not lbl:
                lbl = {"Abnormal":"FAIL","Monitor":"WARN","Normal":"PASS"}.get(s,s)
            c = "#e74c3c" if s=="Abnormal" else ("#e67e22" if s=="Monitor" else "#27ae60")
            return f'<span style="background:{c};color:white;padding:1px 6px;border-radius:8px;font-size:9px;font-weight:700;white-space:nowrap;">{lbl}</span>'

        # Build trend data per circuit: list of {date, ir, pd, ov}
        _trend = {}
        def _ir_score(v):
            try:
                v = float(v)
                return 20 if v < 1000 else (50 if v < 10000 else 100)
            except Exception:
                return 100
        def _pd_score(v):
            # HV 115 kV criteria: (5 pC → 100), (50 pC → 60), (100 pC → 20)
            try:
                v = float(v)
                return 20 if v > 100 else (50 if v > 50 else (80 if v > 5 else 100))
            except Exception:
                return 100
        for _tr in _trend_rows:
            _key = str(_tr.get("circuit","")).strip()
            if not _key: continue
            _ir_s = _ir_score(_tr.get("ir_value"))
            _pd_s = _pd_score(_tr.get("pd_value"))
            _trend.setdefault(_key,[]).append({
                "d": str(_tr.get("inspect_date",""))[:10],
                "ir": _ir_s,
                "pd": _pd_s,
                "ov": min(_ir_s, _pd_s),
            })

        # ── GAUGE SVG (speedometer with animated needle) ────────────
        _nd = f"{-90.0 + (_avg_hs / 100.0) * 180.0:.1f}"
        _cond_txt = "GOOD" if _avg_hs >= 80 else ("MONITOR" if _avg_hs >= 50 else "CRITICAL")
        _cond_col = "#27ae60" if _avg_hs >= 80 else ("#f39c12" if _avg_hs >= 50 else "#e74c3c")
        _gauge_svg = (
            f'<style>'
            f'.ug-gn{{transform-origin:100px 95px;'
            f'animation:ug-ga 1.5s cubic-bezier(.25,.46,.45,.94) both;}}'
            f'@keyframes ug-ga{{from{{transform:rotate(-90deg);}}'
            f'to{{transform:rotate({_nd}deg);}}}}'
            f'</style>'
            f'<div style="text-align:center;">'
            f'<svg width="146" height="82" viewBox="-5 5 215 121">'
            f'<path d="M 25 95 A 75 75 0 0 1 175 95" fill="none" stroke="#e0e0e0" stroke-width="22"/>'
            f'<path d="M 25 95 A 75 75 0 0 1 100 20" fill="none" stroke="#e74c3c" stroke-width="22"/>'
            f'<path d="M 100 20 A 75 75 0 0 1 160.7 50.9" fill="none" stroke="#f39c12" stroke-width="22"/>'
            f'<path d="M 160.7 50.9 A 75 75 0 0 1 175 95" fill="none" stroke="#27ae60" stroke-width="22"/>'
            f'<g class="ug-gn" transform="rotate({_nd},100,95)">'
            f'<polygon points="100,36 96.5,90 103.5,90" fill="#37474f"/>'
            f'<circle cx="100" cy="95" r="9" fill="#37474f"/>'
            f'<circle cx="100" cy="95" r="5" fill="white"/>'
            f'</g>'
            f'<text x="100" y="75" text-anchor="middle" font-size="26" font-weight="700" '
            f'fill="{_hs_col}" font-family="sans-serif">{_avg_hs:.0f}%</text>'
            f'</svg>'
            f'<div style="font-size:16px;font-weight:700;color:{_cond_col};'
            f'letter-spacing:1px;margin-top:-4px;">{_cond_txt}</div>'
            f'</div>'
        )

        # ── Latest Test Summary rows (Phase A / B / C) ───────────────
        _ts_html = ""
        _phase_colors = {"A":"#dc3545","B":"#ffc107","C":"#2196f3"}
        for _clet in ["A", "B", "C"]:
            if "Phase" in _ov_df.columns and not _ov_df[_ov_df["Phase"]==_clet].empty:
                _fdf_ts = _ov_df[_ov_df["Phase"]==_clet]
            else:
                _fi = ord(_clet) - 65
                _fdf_ts = _circ_df(_feeders[_fi]) if _fi < len(_feeders) else pd.DataFrame()
            _fn_list = sorted(_fdf_ts["Feeder"].dropna().unique().tolist()) if "Feeder" in _fdf_ts.columns else []
            _fn_short = " / ".join(_fn_list) if _fn_list else f"Phase {_clet}"
            _mh_ts = _fdf_ts["Name"].tolist() if "Name" in _fdf_ts.columns else []
            # Use each manhole's worst-of-3-cores aggregate status, not the
            # per-core "_a/_b/_c" suffix (which is unrelated to the feeder
            # Phase A/B/C letter and was masking Abnormal cores under _b/_c).
            _ir_vals_ts = [_insp_data[n].get("ir_status") for n in _mh_ts if n in _insp_data]
            _ir_vals_ts = [v for v in _ir_vals_ts if v]
            _pd_vals_ts = [_insp_data[n].get("pd_status") for n in _mh_ts if n in _insp_data]
            _pd_vals_ts = [v for v in _pd_vals_ts if v]
            _ir_s = "Abnormal" if "Abnormal" in _ir_vals_ts else ("Monitor" if "Monitor" in _ir_vals_ts else "Normal")
            _pd_s = "Abnormal" if "Abnormal" in _pd_vals_ts else ("Monitor" if "Monitor" in _pd_vals_ts else "Normal")
            _ov_s = "Abnormal" if "Abnormal" in (_ir_s, _pd_s) else ("Monitor" if "Monitor" in (_ir_s, _pd_s) else "Normal")
            _ir_v = {"Normal":">10,000","Monitor":"1,000–10,000","Abnormal":"<1,000"}.get(_ir_s, "—")
            _pd_v = {"Normal":"<5 pC","Monitor":"5–50 pC","Abnormal":">100 pC"}.get(_pd_s, "—")
            _pc = _phase_colors.get(_clet, "#607d8b")
            _ts_html += (
                f'<tr style="border-bottom:1px solid #f0f0f0;height:33%;">'
                f'<td style="padding:3px 5px;text-align:center;">'
                f'<span style="background:{_pc};color:{"#333" if _clet=="B" else "white"};'
                f'padding:1px 6px;border-radius:4px;font-size:9px;font-weight:700;">{_clet}</span></td>'
                f'<td style="padding:3px 4px;font-size:8.5px;text-align:center;color:#555;">{_ir_v}</td>'
                f'<td style="padding:3px 4px;font-size:8.5px;text-align:center;color:#555;">{_pd_v}</td>'
                f'<td style="padding:3px 4px;text-align:center;">{_sbadge(_ov_s)}</td>'
                f'</tr>'
            )

        # ── Phase Health rows (Phase A / B / C) ──────────────────────
        _ch_html = ""
        for _clet in ["A", "B", "C"]:
            if "Phase" in _ov_df.columns and not _ov_df[_ov_df["Phase"]==_clet].empty:
                _fdf = _ov_df[_ov_df["Phase"]==_clet]
                _fn_list = sorted(_fdf["Feeder"].dropna().unique().tolist()) if "Feeder" in _fdf.columns else []
                _fn = ", ".join(_fn_list) if _fn_list else f"Circuit {_clet}"
            else:
                _fi = ord(_clet) - 65
                if _fi < len(_feeders):
                    _fn = _feeders[_fi]
                    _fdf = _circ_df(_fn)
                else:
                    _fn = f"Circuit {_clet}"
                    _fdf = pd.DataFrame()
            if _fdf.empty:
                _fhs, _f_ab, _f_mo = 0.0, 0, 0
            else:
                _fhs_val = _fdf["Health Score"].mean() if "Health Score" in _fdf.columns else 0.0
                _fhs  = round(_fhs_val, 1) if not pd.isna(_fhs_val) else 0.0
                _f_ab = int((_fdf["Status"]=="Abnormal").sum()) if "Status" in _fdf.columns else 0
                _f_mo = int((_fdf["Status"]=="Monitor").sum())  if "Status" in _fdf.columns else 0
            _risk = "HIGH" if _f_ab>0 else ("MEDIUM" if _f_mo>0 else ("LOW" if not _fdf.empty else "—"))
            _rc   = "#e74c3c" if _risk=="HIGH" else ("#e67e22" if _risk=="MEDIUM" else ("#27ae60" if _risk=="LOW" else "#aaa"))
            _bc   = "#27ae60" if _fhs>=80 else ("#ffc107" if _fhs>=50 else ("#e74c3c" if _fhs>0 else "#bbb"))
            _bw   = int(min(_fhs, 100))
            _mask = 100 - _bw
            # Plain-text issue list for a native title tooltip. A styled popup
            # can't be used here: this box has overflow:hidden (needed for the
            # grid layout + animated health bars), which clips any absolutely
            # positioned dropdown. A native title tooltip renders at the
            # browser level and is never clipped, so the full list always shows.
            if not _fdf.empty and "Status" in _fdf.columns:
                _abn_names = [str(_dr.get("Name","?")).replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","")
                              for _, _dr in _fdf[_fdf["Status"]=="Abnormal"].iterrows()]
                _mon_names = [str(_dr.get("Name","?")).replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","")
                              for _, _dr in _fdf[_fdf["Status"]=="Monitor"].iterrows()]
                _tip_lines = []
                if _abn_names:
                    _tip_lines.append("Critical: " + ", ".join(_abn_names))
                if _mon_names:
                    _tip_lines.append("Warning: " + ", ".join(_mon_names))
                _det_plain = "&#10;".join(_tip_lines) if _tip_lines else "All Normal"
            else:
                _det_plain = "No data"
            _clet_color = "#333" if _clet == "B" else "white"
            _score_str = "—" if _fdf.empty else f"{_fhs}%"
            _ch_html += (
                f'<tr style="border-bottom:1px solid #f0f0f0;height:33%;">'
                f'<td style="padding:2px 6px;text-align:center;">'
                f'<span style="background:{_phase_colors.get(_clet,"#607d8b")};'
                f'color:{_clet_color};'
                f'width:20px;height:20px;border-radius:50%;display:inline-flex;'
                f'align-items:center;justify-content:center;'
                f'font-size:10px;font-weight:700;">'
                f'{_clet}</span></td>'
                f'<style>@keyframes ugmask{_clet}{{from{{width:100%}}to{{width:{_mask}%}}}}</style>'
                f'<td style="padding:2px 6px;">'
                f'<div style="position:relative;border-radius:4px;height:8px;width:100%;min-width:60px;overflow:hidden;'
                f'background:linear-gradient(to right,#e74c3c 0%,#e74c3c 50%,#ffc107 50%,#ffc107 80%,#27ae60 80%,#27ae60 100%);">'
                f'<div style="position:absolute;right:0;top:0;height:100%;border-radius:0 4px 4px 0;'
                f'background:rgba(235,235,235,0.92);'
                f'width:{_mask}%;animation:ugmask{_clet} 1.2s cubic-bezier(.25,.46,.45,.94) both;"></div>'
                f'</div></td>'
                f'<td style="padding:2px 4px;font-size:10px;font-weight:700;color:{_bc};text-align:center;">'
                f'{_score_str}</td>'
                f'<td style="padding:2px 4px;text-align:center;">'
                f'<span style="background:{_rc};color:white;padding:1px 5px;border-radius:6px;'
                f'font-size:9px;font-weight:700;">{_risk}</span></td>'
                f'<td style="padding:2px 4px;text-align:center;">'
                f'<span title="Phase {_clet} Issues&#10;{_det_plain}" '
                f'style="cursor:help;display:inline-flex;gap:4px;align-items:center;'
                f'padding:1px 4px;border-radius:4px;background:#f5f5f5;border:1px solid #e0e0e0;">'
                f'<span style="color:#e74c3c;font-size:9px;font-weight:700;">{_f_ab}C</span>'
                f'<span style="color:#aaa;font-size:8px;">|</span>'
                f'<span style="color:#e67e22;font-size:9px;font-weight:700;">{_f_mo}W</span>'
                f'</span></td>'
                f'</tr>'
            )

        # ── Route segment view — Phase A / B / C in parallel ─────────
        def _seg_wst(df):
            if df.empty or "Status" not in df.columns: return "Normal"
            ss = df["Status"].tolist()
            return "Abnormal" if "Abnormal" in ss else ("Monitor" if "Monitor" in ss else "Normal")
        def _seg_clr(s): return "#e74c3c" if s=="Abnormal" else ("#ffc107" if s=="Monitor" else "#27ae60")

        _seg_html = ""
        _seg_full_html = ""
        for _cl2 in ["A", "B", "C"]:
            if "Phase" in _ov_df.columns and not _ov_df[_ov_df["Phase"]==_cl2].empty:
                _fdf2 = _ov_df[_ov_df["Phase"]==_cl2].reset_index(drop=True)
            else:
                _fi2 = ord(_cl2) - 65
                _fdf2 = _circ_df(_feeders[_fi2]).reset_index(drop=True) if _fi2 < len(_feeders) else pd.DataFrame()
            _pc2 = _phase_colors.get(_cl2, "#607d8b")
            _lc2 = "#333" if _cl2 == "B" else "white"

            if _fdf2.empty:
                _seg_html += (
                    f'<div style="display:flex;align-items:center;gap:6px;margin-bottom:8px;">'
                    f'<span style="background:{_pc2};color:{_lc2};padding:2px 7px;border-radius:3px;'
                    f'font-size:10px;font-weight:700;">{_cl2}</span>'
                    f'<span style="font-size:8px;color:#aaa;font-style:italic;">No data</span>'
                    f'</div>'
                )
                _seg_full_html += f'<div style="margin-bottom:8px;font-family:sans-serif;font-size:12px;"><b>Phase {_cl2}</b>: No data</div>'
                continue

            _dots_html = ""
            for _, _row2 in _fdf2.iterrows():
                _mn2 = str(_row2.get("Name", ""))
                _st2 = str(_row2.get("Status", "Normal"))
                _mc2 = "#e74c3c" if _st2 == "Abnormal" else ("#f39c12" if _st2 == "Monitor" else "#27ae60")
                _mn2_d = re.sub(r"MH-[A-Za-z0-9]+-", "", _mn2)
                _hj2 = int(_row2.get("Has Joint", 0)) if _row2.get("Has Joint") not in ("", None) else 0
                _shape2 = "border-radius:50%;" if not _hj2 else "border-radius:2px;"
                
                _dots_html += (
                    f'<div style="flex:0 0 auto;width:60px;display:flex;flex-direction:column;align-items:center;'
                    f'justify-content:space-between;z-index:1;padding:0 2px;">'
                    f'<div style="font-size:10px;font-weight:700;color:#222;white-space:nowrap;'
                    f'overflow:hidden;text-overflow:ellipsis;max-width:100%;text-align:center;margin-bottom:4px;" title="{_mn2}">{_mn2_d}</div>'
                    f'<div style="width:16px;height:16px;{_shape2}background:{_mc2};'
                    f'border:2px solid white;box-shadow:0 1px 3px rgba(0,0,0,0.4);flex-shrink:0;'
                    f'display:flex;align-items:center;justify-content:center;">'
                    f"""{'<span style="color:white;font-size:10px;">★</span>' if _hj2 else ""}"""
                    f'</div>'
                    f'<div style="font-size:9px;font-weight:600;color:#666;white-space:nowrap;'
                    f'margin-top:4px;text-align:center;">{_st2}</div>'
                    f'</div>'
                )
            
            _seg_full_html += (
                f'<div style="margin-bottom:16px;border:1px solid #dde3ea;border-radius:6px;padding:12px;background:white;font-family:sans-serif;">'
                f'<div style="display:flex;align-items:center;">'
                f'<div style="font-size:12px;font-weight:700;color:{_lc2};background:{_pc2};'
                f'border-radius:4px;padding:4px 10px;flex-shrink:0;margin-right:12px;">Phase {_cl2}</div>'
                f'<div style="flex:1;position:relative;display:flex;align-items:stretch;overflow-x:auto;padding:12px 0;background:#f8f9fa;border-radius:4px;border:1px solid #eee;">'
                f'<div style="position:absolute;left:30px;right:30px;top:50%;height:4px;background:{_pc2};'
                f'transform:translateY(-50%);border-radius:2px;opacity:0.4;z-index:0;"></div>'
                f'{_dots_html}'
                f'</div>'
                f'</div>'
                f'</div>'
            )

            _n2 = len(_fdf2)
            _ssz = max(1, (_n2 + 3) // 4)
            _sects2 = [_fdf2.iloc[i:i+_ssz] for i in range(0, _n2, _ssz)]
            while len(_sects2) < 4: _sects2.append(pd.DataFrame())
            _sects2 = _sects2[:4]

            _fmh = str(_fdf2.iloc[0].get("Name","MH-1"))

            _lr = f'<div></div><div></div><div></div>'
            for _si2 in range(4):
                _sv = _sects2[_si2]
                if not _sv.empty:
                    _nm1 = str(_sv.iloc[0].get("Name","")).replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","")
                    _nm2 = str(_sv.iloc[-1].get("Name","")).replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","") if len(_sv)>1 else ""
                    _rng = f"{_nm1}–{_nm2}" if _nm2 else _nm1
                else:
                    _rng = "—"
                _lr += (
                    f'<div style="text-align:center;padding-bottom:1px;min-width:0;overflow:hidden;">'
                    f'<div style="font-size:7.5px;font-weight:700;color:#333;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">SECTION {_cl2}{_si2+1}</div>'
                    f'<div style="font-size:6px;color:#888;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{_rng}</div>'
                    f'</div>'
                )
                if _si2 < 3: _lr += f'<div></div>'
            _lr += f'<div></div>'

            _trk = "linear-gradient(to bottom,transparent 44%,#c8c8c8 44%,#c8c8c8 56%,transparent 56%)"
            _jdash_start = f'<div style="width:6px;height:4px;background:{_pc2};border-radius:1px;flex-shrink:0;"></div>'
            _fmh_d = _fmh.replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","")
            _lnr = (
                f'<div style="display:flex;align-items:center;padding-right:6px;">'
                f'<span style="background:{_pc2};color:{_lc2};padding:2px 8px;border-radius:3px;'
                f'font-size:10px;font-weight:700;">{_cl2}</span></div>'
                f'<div style="font-size:7px;color:#555;white-space:nowrap;padding-right:5px;">{_fmh_d}</div>'
                f'<div style="height:18px;display:flex;align-items:center;gap:2px;background:{_trk};padding:0 2px;">'
                f'{_jdash_start}{_jdash_start}'
                f'</div>'
            )
            for _si2 in range(4):
                _sv = _sects2[_si2]
                _dc = _seg_clr(_seg_wst(_sv))
                _lnr += (
                    f'<div style="height:18px;background:{_trk};'
                    f'display:flex;align-items:center;justify-content:center;">'
                    f'<div style="width:14px;height:14px;border-radius:50%;background:{_dc};'
                    f'flex-shrink:0;border:2px solid white;box-shadow:0 0 3px rgba(0,0,0,0.35);"></div>'
                    f'</div>'
                )
                if _si2 < 3:
                    _jdash = f'<div style="width:6px;height:4px;background:{_pc2};border-radius:1px;flex-shrink:0;"></div>'
                    _lnr += (
                        f'<div style="height:18px;display:flex;align-items:center;'
                        f'justify-content:center;gap:2px;background:{_trk};">'
                        f'{_jdash}{_jdash}{_jdash}'
                        f'</div>'
                    )
            _lnr += (
                f'<div style="height:18px;display:flex;align-items:center;gap:2px;background:{_trk};padding:0 2px;">'
                f'{_jdash_start}{_jdash_start}'
                f'</div>'
            )

            _seg_html += (
                f'<div style="display:grid;'
                f'grid-template-columns:auto auto auto 1fr auto 1fr auto 1fr auto 1fr auto;'
                f'margin-bottom:2px;align-items:center;min-width:0;overflow:hidden;">'
                f'{_lr}{_lnr}'
                f'</div>'
            )

        # ── Critical/Warning zoom — grouped by zone, severity first ──
        _issue_lbl = {
            "ir_status_a":  {"Abnormal":"IR-A LOW",        "Monitor":"IR-A MODERATE"},
            "ir_status_b":  {"Abnormal":"IR-B LOW",        "Monitor":"IR-B MODERATE"},
            "ir_status_c":  {"Abnormal":"IR-C LOW",        "Monitor":"IR-C MODERATE"},
            "pd_status_a":  {"Abnormal":"PD-A HIGH",       "Monitor":"PD-A MODERATE"},
            "pd_status_b":  {"Abnormal":"PD-B HIGH",       "Monitor":"PD-B MODERATE"},
            "pd_status_c":  {"Abnormal":"PD-C HIGH",       "Monitor":"PD-C MODERATE"},
            "link_box_a":   {"Abnormal":"LBOX-A FAULT",    "Monitor":"LBOX-A WARN"},
            "link_box_b":   {"Abnormal":"LBOX-B FAULT",    "Monitor":"LBOX-B WARN"},
            "link_box_c":   {"Abnormal":"LBOX-C FAULT",    "Monitor":"LBOX-C WARN"},
            "current_a":    {"Abnormal":"CURR-A HIGH",     "Monitor":"CURR-A WARN"},
            "current_b":    {"Abnormal":"CURR-B HIGH",     "Monitor":"CURR-B WARN"},
            "current_c":    {"Abnormal":"CURR-C HIGH",     "Monitor":"CURR-C WARN"},
            "visual_jacket_a": {"Abnormal":"JACKET A DEFECT",  "Monitor":"JACKET A WARN"},
            "visual_jacket_b": {"Abnormal":"JACKET B DEFECT",  "Monitor":"JACKET B WARN"},
            "visual_jacket_c": {"Abnormal":"JACKET C DEFECT",  "Monitor":"JACKET C WARN"},
            "visual_joint_a":  {"Abnormal":"JOINT A DEFECT",   "Monitor":"JOINT A WARN"},
            "visual_joint_b":  {"Abnormal":"JOINT B DEFECT",   "Monitor":"JOINT B WARN"},
            "visual_joint_c":  {"Abnormal":"JOINT C DEFECT",   "Monitor":"JOINT C WARN"},
            "visual_shield_a": {"Abnormal":"SHIELD A FAULT",   "Monitor":"SHIELD A WARN"},
            "visual_shield_b": {"Abnormal":"SHIELD B FAULT",   "Monitor":"SHIELD B WARN"},
            "visual_shield_c": {"Abnormal":"SHIELD C FAULT",   "Monitor":"SHIELD C WARN"},
        }
        # Build per-zone defect lists from actual inspection data
        # tuple: (manhole_name, severity, [issue_labels], phase)
        _crit_data = {}
        _PH_FLDS3 = {
            "A": ["ir_status_a","pd_status_a","link_box_a","current_a","visual_jacket_a","visual_joint_a","visual_shield_a"],
            "B": ["ir_status_b","pd_status_b","link_box_b","current_b","visual_jacket_b","visual_joint_b","visual_shield_b"],
            "C": ["ir_status_c","pd_status_c","link_box_c","current_c","visual_jacket_c","visual_joint_c","visual_shield_c"],
        }
        for _, _r3x in _ov_df.iterrows():
            _mn3 = str(_r3x.get("Name",""))
            _z3  = str(_r3x.get("Zone","Unknown"))
            _mi3 = _insp_data.get(_mn3, {})
            if not _mi3:
                _mh_st3 = str(_r3x.get("Status","Normal"))
                if _mh_st3 not in ("Abnormal","Monitor"):
                    continue
                _ph3 = str(_r3x.get("Phase","")).strip().upper()
                if not _ph3 or _ph3 not in ("A","B","C"):
                    _pm3 = re.match(r".*-([A-C])-\d+$", _mn3)
                    _ph3 = _pm3.group(1) if _pm3 else "?"
                _crit_data.setdefault(_z3, []).append(
                    (_mn3, _mh_st3, ["CRITICAL DEFECT" if _mh_st3=="Abnormal" else "DEFECT MONITOR"], _ph3))
            else:
                # Per-phase analysis: check A, B, C independently
                _added_any3 = False
                for _ph3 in ("A","B","C"):
                    _flds3 = _PH_FLDS3[_ph3]
                    _iss3 = [_issue_lbl[_f3].get(_mi3.get(_f3,""),"")
                             for _f3 in _flds3 if _f3 in _issue_lbl and _mi3.get(_f3) in ("Abnormal","Monitor")]
                    _iss3 = [i for i in _iss3 if i]
                    if _iss3:
                        _ms3 = "Abnormal" if any(_mi3.get(_f3)=="Abnormal" for _f3 in _flds3) else "Monitor"
                        _crit_data.setdefault(_z3, []).append((_mn3, _ms3, _iss3, _ph3))
                        _added_any3 = True
                if not _added_any3:
                    # Fallback: overall_status or manholes.status
                    _ov3 = _mi3.get("overall_status","Normal")
                    if _ov3 not in ("Abnormal","Monitor"):
                        _mh_st3 = str(_r3x.get("Status","Normal"))
                        if _mh_st3 not in ("Abnormal","Monitor"):
                            continue
                        _iss3 = ["CRITICAL DEFECT" if _mh_st3=="Abnormal" else "DEFECT MONITOR"]
                        _ms3  = _mh_st3
                    else:
                        _iss3 = ["CRITICAL DEFECT" if _ov3=="Abnormal" else "DEFECT MONITOR"]
                        _ms3  = "Abnormal" if _ov3=="Abnormal" else "Monitor"
                    _ph3 = str(_r3x.get("Phase","")).strip().upper() or "?"
                    _crit_data.setdefault(_z3, []).append((_mn3, _ms3, _iss3, _ph3))

        # Within each zone: Abnormal first, then Monitor, then by name
        for _z3 in _crit_data:
            _crit_data[_z3].sort(key=lambda x: (0 if x[1]=="Abnormal" else 1, x[3], x[0]))

        # Zones sorted: Critical zones first, then Warning, then by name
        _crit_zones_sorted = sorted(
            _crit_data.keys(),
            key=lambda z: (0 if any(m[1]=="Abnormal" for m in _crit_data[z]) else 1, z)
        )

        if not _crit_data:
            _crit_data = {
                "Zone 1": [("MH-31","Abnormal",["PD HIGH"],"A"),
                           ("MH-32","Abnormal",["IR LOW"],"B"),
                           ("MH-33","Monitor",["PD MODERATE"],"C")],
                "Zone 2": [("MH-17","Monitor",["PD MODERATE"],"A"),
                           ("MH-18","Monitor",["IR MODERATE"],"B")],
                "Zone 3": [("MH-44","Abnormal",["SHEATH VOLT HIGH"],"A"),
                           ("MH-45","Monitor",["IR MODERATE"],"C")],
            }
            _crit_zones_sorted = ["Zone 1", "Zone 3", "Zone 2"]

        _ph_line_colors = {"A": "#e74c3c", "B": "#e8a020", "C": "#2980b9"}

        def _crit_phase_line(ph_nodes, ph_label, line_color):
            if not ph_nodes:
                return ""
            _n = len(ph_nodes)
            _fs_n = "4.5px" if _n > 8 else "5px" if _n > 5 else "5.5px"
            _fs_i = "4px"   if _n > 8 else "4.5px" if _n > 5 else "5px"
            _ds   = "6px"   if _n > 8 else "7px" if _n > 5 else "8px"
            _dots = ""
            for _mn3h, _ms3h, _iss3h, _ in ph_nodes:
                _mc3h   = "#e74c3c" if _ms3h=="Abnormal" else ("#f39c12" if _ms3h=="Monitor" else "#27ae60")
                _mn3h_d = re.sub(r"MH-[A-Z0-9]+-", "", _mn3h)
                _iss_txt = _iss3h[0] if _iss3h else ""
                _dots += (
                    f'<div style="flex:1;display:flex;flex-direction:column;align-items:center;'
                    f'justify-content:space-between;z-index:1;min-width:0;overflow:hidden;padding:0 1px;">'
                    f'<div style="font-size:{_fs_n};font-weight:700;color:#222;white-space:nowrap;'
                    f'overflow:hidden;text-overflow:ellipsis;max-width:100%;text-align:center;line-height:1.1;">{_mn3h_d}</div>'
                    f'<div style="width:{_ds};height:{_ds};border-radius:50%;background:{_mc3h};'
                    f'border:1px solid white;box-shadow:0 1px 2px rgba(0,0,0,0.25);flex-shrink:0;"></div>'
                    f'<div style="font-size:{_fs_i};font-weight:600;color:#666;white-space:nowrap;'
                    f'overflow:hidden;text-overflow:ellipsis;max-width:100%;text-align:center;line-height:1.0;">{_iss_txt}</div>'
                    f'</div>'
                )
            return (
                f'<div style="display:flex;align-items:center;margin-bottom:2px;min-height:0;">'
                f'<div style="font-size:5.5px;font-weight:700;color:white;background:{line_color};'
                f'border-radius:2px;padding:1px 2px;flex-shrink:0;margin-right:2px;letter-spacing:0.2px;line-height:1.3;">Ph {ph_label}</div>'
                f'<div style="flex:1;position:relative;display:flex;justify-content:space-evenly;align-items:stretch;overflow:hidden;">'
                f'<div style="position:absolute;left:0;right:0;top:50%;height:1.5px;background:{line_color};'
                f'transform:translateY(-50%);border-radius:1px;opacity:0.5;"></div>'
                f'{_dots}'
                f'</div>'
                f'</div>'
            )

        def _crit_sect_html(zone_name, mhs3):
            _any_abn = any(s=="Abnormal" for _,s,_,_ in mhs3)
            _all_norm = all(s=="Normal" for _,s,_,_ in mhs3)
            if _all_norm:
                _status3 = "NORMAL"; _sc3 = "#27ae60"; _bg3 = "#f0fff4"
                _summary = f"{len(mhs3)} Manhole{'s' if len(mhs3)!=1 else ''} — All Normal"
            else:
                _status3 = "CRITICAL" if _any_abn else "WARNING"
                _sc3     = "#e74c3c" if _any_abn else "#f39c12"
                _bg3     = "#fff5f5" if _any_abn else "#fffbf0"
                _n_abn   = sum(1 for _,s,_,_ in mhs3 if s=="Abnormal")
                _n_mon   = sum(1 for _,s,_,_ in mhs3 if s=="Monitor")
                _summary = f"{_n_abn} Critical, {_n_mon} Warning" if _n_abn else f"{_n_mon} Warning"
            # Group by phase, Abnormal first within each phase
            _by_ph = {}
            for _entry in mhs3:
                _p = _entry[3]
                _by_ph.setdefault(_p, []).append(_entry)
            for _p in _by_ph:
                _by_ph[_p].sort(key=lambda x: (0 if x[1]=="Abnormal" else 1, x[0]))
            _ph_order = [p for p in ["A","B","C","?"] if p in _by_ph]
            _ph_lines = "".join(
                _crit_phase_line(_by_ph[p], p if p != "?" else "A·B·C",
                                 _ph_line_colors.get(p, "#27ae60") if not _all_norm else "#27ae60")
                for p in _ph_order
            )
            return (
                f'<div style="flex:0 0 auto;padding:3px 5px;border-right:1px solid #e8e8e8;min-width:180px;'
                f'display:flex;flex-direction:column;justify-content:center;background:{_bg3};'
                f'border-radius:4px;margin:1px;overflow:hidden;">'
                f'<div style="font-size:7.5px;font-weight:700;color:{_sc3};text-align:center;'
                f'letter-spacing:0.3px;line-height:1.2;white-space:nowrap;">{zone_name} ({_status3})</div>'
                f'<div style="font-size:5.5px;color:#888;text-align:center;margin-bottom:3px;">{_summary}</div>'
                f'{_ph_lines}'
                f'</div>'
            )

        # Include ALL zones: Critical/Warning first, then Normal zones
        _all_zones_in_df = (sorted(_ov_df["Zone"].dropna().unique().tolist())
                            if "Zone" in _ov_df.columns else [])
        _normal_zones = [z for z in _all_zones_in_df if z not in _crit_data]
        for _nz in _normal_zones:
            _nz_rows = _ov_df[_ov_df["Zone"]==_nz] if "Zone" in _ov_df.columns else pd.DataFrame()
            _nz_mhs = []
            for _, _nzr in _nz_rows.iterrows():
                _nzmn = str(_nzr.get("Name",""))
                _nzph = str(_nzr.get("Phase","")).strip().upper()
                if not _nzph or _nzph not in ("A","B","C"):
                    _nzph = "?"
                _nz_mhs.append((_nzmn, "Normal", [], _nzph))
            if _nz_mhs:
                _crit_data[_nz] = _nz_mhs
        _all_zones_sorted = _crit_zones_sorted + sorted(_normal_zones)

        _crit_sects = "".join(_crit_sect_html(z, _crit_data[z]) for z in _all_zones_sorted)

        # Build full popup HTML — same line/dot layout, larger size, one zone per row
        def _crit_popup_phase_line(ph_nodes, ph_label, line_color):
            _dots = ""
            for _mn, _ms, _iss, _ in ph_nodes:
                _mc = "#e74c3c" if _ms=="Abnormal" else ("#f39c12" if _ms=="Monitor" else "#27ae60")
                _mn_d = re.sub(r"MH-[A-Z0-9]+-", "", _mn)
                # Stack each issue on its own line so labels wrap within the node column
                _iss_lines = "<br>".join(_iss) if _iss else ("✓ OK" if _ms=="Normal" else "")
                _dots += (
                    f'<div style="flex:1 1 0;min-width:72px;max-width:130px;display:flex;flex-direction:column;'
                    f'align-items:center;z-index:1;padding:0 4px;box-sizing:border-box;">'
                    f'<div style="font-size:9px;font-weight:700;color:#222;text-align:center;'
                    f'line-height:1.3;margin-bottom:2px;">{_mn_d}</div>'
                    f'<div style="width:14px;height:14px;border-radius:50%;background:{_mc};'
                    f'border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,0.3);flex-shrink:0;margin-bottom:4px;"></div>'
                    f'<div style="font-size:7.5px;font-weight:600;color:#555;text-align:center;'
                    f'line-height:1.3;word-break:break-word;width:100%;">{_iss_lines}</div>'
                    f'</div>'
                )
            return (
                f'<div style="display:flex;align-items:flex-start;margin-bottom:10px;">'
                f'<div style="font-size:9px;font-weight:700;color:white;background:{line_color};'
                f'border-radius:4px;padding:3px 6px;flex-shrink:0;margin-right:8px;min-width:36px;text-align:center;margin-top:14px;">Ph {ph_label}</div>'
                f'<div style="flex:1;position:relative;display:flex;justify-content:space-evenly;align-items:flex-start;overflow-x:auto;padding:4px 0;">'
                f'<div style="position:absolute;left:0;right:0;top:22px;height:2px;background:{line_color};'
                f'border-radius:1px;opacity:0.5;z-index:0;"></div>'
                f'{_dots}'
                f'</div>'
                f'</div>'
            )

        _crit_full_parts = []
        for _zn in _all_zones_sorted:
            _zm = _crit_data[_zn]
            _z_abn   = any(m[1]=="Abnormal" for m in _zm)
            _z_norm  = all(m[1]=="Normal"   for m in _zm)
            if _z_norm:
                _zsc = "#27ae60"; _zbg = "#f0fff4"; _zst = "NORMAL"
                _zsumm = f"{len(_zm)} Manhole{'s' if len(_zm)!=1 else ''} — All Normal"
            else:
                _zsc = "#e74c3c" if _z_abn else "#f39c12"
                _zbg = "#fff5f5" if _z_abn else "#fffbf0"
                _zst = "CRITICAL" if _z_abn else "WARNING"
                _n_abn = sum(1 for _,s,_,_ in _zm if s=="Abnormal")
                _n_mon = sum(1 for _,s,_,_ in _zm if s=="Monitor")
                _zsumm = f"{_n_abn} Critical, {_n_mon} Warning" if _n_abn else f"{_n_mon} Warning"
            _by_ph_f = {}
            for _e in _zm:
                _by_ph_f.setdefault(_e[3], []).append(_e)
            for _p in _by_ph_f:
                _by_ph_f[_p].sort(key=lambda x: (0 if x[1]=="Abnormal" else 1, x[0]))
            _ph_order_f = [p for p in ["A","B","C","?"] if p in _by_ph_f]
            _ph_lines_f = "".join(
                _crit_popup_phase_line(_by_ph_f[p], p if p != "?" else "A·B·C",
                                       _ph_line_colors.get(p, "#27ae60") if not _z_norm else "#27ae60")
                for p in _ph_order_f
            )
            _crit_full_parts.append(
                f'<div style="margin-bottom:14px;border:1px solid #ddd;border-radius:6px;overflow:hidden;font-family:sans-serif;">'
                f'<div style="background:{_zsc};color:white;padding:6px 12px;display:flex;justify-content:space-between;align-items:center;">'
                f'<span style="font-size:12px;font-weight:700;letter-spacing:0.4px;">{_zn} — {_zst}</span>'
                f'<span style="font-size:10px;opacity:0.85;">{_zsumm}</span>'
                f'</div>'
                f'<div style="padding:10px 12px;background:{_zbg};">{_ph_lines_f}</div>'
                f'</div>'
            )
        _crit_full_html = "".join(_crit_full_parts) or "<p style='color:#aaa;font-family:sans-serif;padding:12px;'>No zone data found.</p>"

        # Table view for popup
        _th_ct = "padding:6px 10px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #ddd;white-space:nowrap;"
        _crit_table_parts = [
            f'<table style="width:100%;border-collapse:collapse;font-family:sans-serif;font-size:10px;">'
            f'<thead><tr style="background:#f0f4f8;">'
            f'<th style="{_th_ct}">Zone</th>'
            f'<th style="{_th_ct}">Phase</th>'
            f'<th style="{_th_ct}">Manhole</th>'
            f'<th style="{_th_ct}">Severity</th>'
            f'<th style="{_th_ct}">Issues</th>'
            f'</tr></thead><tbody>'
        ]
        for _zn in _all_zones_sorted:
            _zm = _crit_data[_zn]
            _z_abn  = any(m[1]=="Abnormal" for m in _zm)
            _z_norm = all(m[1]=="Normal"   for m in _zm)
            _zsc = "#27ae60" if _z_norm else ("#e74c3c" if _z_abn else "#f39c12")
            _by_ph_t = {}
            for _e in _zm:
                _by_ph_t.setdefault(_e[3], []).append(_e)
            for _p in _by_ph_t:
                _by_ph_t[_p].sort(key=lambda x: (0 if x[1]=="Abnormal" else 1, x[0]))
            _ph_ord_t = [p for p in ["A","B","C","?"] if p in _by_ph_t]
            _zone_rows = [(mn, ms, iss, p) for p in _ph_ord_t for mn,ms,iss,_ in _by_ph_t[p]]
            for _ri, (_mn, _ms, _iss, _p) in enumerate(_zone_rows):
                _svc = "#27ae60" if _ms=="Normal" else ("#e74c3c" if _ms=="Abnormal" else "#f39c12")
                _plc = _ph_line_colors.get(_p, "#27ae60")
                _pdisp = "A·B·C" if _p == "?" else _p
                _zbg_row = "#f5fff8" if _z_norm else ("#fff9f9" if _z_abn else "#fffdf0")
                _zone_cell = (
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;vertical-align:middle;'
                    f'background:{_zbg_row};">'
                    f'<span style="background:{_zsc};color:white;padding:2px 6px;border-radius:3px;'
                    f'font-size:9px;font-weight:700;">{_zn}</span></td>'
                ) if _ri == 0 else (
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;background:{_zbg_row};"></td>'
                )
                _crit_table_parts.append(
                    f'<tr style="border-bottom:1px solid #f5f5f5;">'
                    f'{_zone_cell}'
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;text-align:center;">'
                    f'<span style="background:{_plc};color:white;padding:1px 7px;border-radius:3px;font-size:9px;font-weight:700;">Ph {_pdisp}</span></td>'
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;font-weight:600;color:#222;">{_mn}</td>'
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;text-align:center;">'
                    f'<span style="background:{_svc};color:white;padding:1px 7px;border-radius:3px;font-size:9px;font-weight:700;">{_ms.upper()}</span></td>'
                    f'<td style="padding:5px 10px;border-bottom:1px solid #f0f0f0;color:#444;">{(" / ".join(_iss)) if _iss else "All Normal"}</td>'
                    f'</tr>'
                )
        _crit_table_parts.append("</tbody></table>")
        _crit_table_html = "".join(_crit_table_parts) if len(_crit_table_parts) > 1 else "<p style='color:#aaa;font-family:sans-serif;padding:12px;'>No defects found.</p>"

        _z1_debug = ""

        _crit_zoom = (
            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;padding:0 8px 4px 8px;box-sizing:border-box;height:100%;display:flex;flex-direction:column;overflow:hidden;">'
            f'<div id="ug-crit-hdr" style="display:block;font-size:8.5px;font-weight:700;color:white;letter-spacing:0.5px;text-transform:uppercase;text-align:center;background:#00b8eb;padding:5px 8px;margin:0 -8px 4px -8px;border-radius:4px 4px 0 0;flex-shrink:0;cursor:pointer;user-select:none;" title="Click to view full list">All Zone Status (Zoom View) ▸</div>'
            f'<div style="display:flex;flex:1;align-items:stretch;min-height:0;overflow-x:auto;overflow-y:hidden;">{_crit_sects}</div>'
            f'<div style="font-size:7px;color:#aaa;margin-top:2px;border-top:1px solid #f0f0f0;padding-top:2px;flex-shrink:0;white-space:nowrap;">'
            f'<span style="color:#e74c3c;">&#9679;</span> Critical &nbsp;<span style="color:#f39c12;">&#9679;</span> Warning &nbsp;<span style="color:#27ae60;">&#9679;</span> Normal — Critical zones first'
            f'</div></div>'
        )

        # ── Risk Assessment — computed from DB ───────────────────────
        _rclr = {"LOW": "#27ae60", "MEDIUM": "#e8a020", "HIGH": "#e74c3c"}
        _th_s = ("padding:4px 5px;font-size:7.5px;color:#555;font-weight:700;"
                 "text-align:center;border-bottom:1px solid #dde3ea;letter-spacing:0.3px;")
        _phase_trends = db.get_phase_trend() if _db_connected else {}
        _risk_rows = ""
        for _cl_r in ["A", "B", "C"]:
            if "Phase" in _ov_df.columns and not _ov_df[_ov_df["Phase"]==_cl_r].empty:
                _fdf_r = _ov_df[_ov_df["Phase"]==_cl_r]
            else:
                _fi_r = ord(_cl_r) - 65
                _fn_r0 = _feeders[_fi_r] if _fi_r < len(_feeders) else ""
                _fdf_r = _circ_df(_fn_r0) if _fn_r0 else pd.DataFrame()
            _has_r = not _fdf_r.empty
            _fhs_val_r = _fdf_r["Health Score"].mean() if _has_r and "Health Score" in _fdf_r.columns else None
            _fhs_r = round(float(_fhs_val_r), 1) if _fhs_val_r is not None and not pd.isna(_fhs_val_r) else 0.0
            _n_ab_r = int((_fdf_r["Status"] == "Abnormal").sum()) if _has_r and "Status" in _fdf_r.columns else 0
            _n_mo_r = int((_fdf_r["Status"] == "Monitor").sum()) if _has_r and "Status" in _fdf_r.columns else 0
            if _has_r and _n_ab_r > 0:
                _risk_r = "HIGH"
            elif _has_r and _n_mo_r > 0:
                _risk_r = "MEDIUM"
            else:
                _risk_r = ("HIGH" if _fhs_r < 60 else ("MEDIUM" if _fhs_r < 80 else "LOW")) if _has_r else "—"
            _n_norm_r = int((_fdf_r["Status"] == "Normal").sum()) if _has_r and "Status" in _fdf_r.columns else 0
            _pct_norm_r = _n_norm_r / len(_fdf_r) * 100 if _has_r and len(_fdf_r) > 0 else 0
            _rely_r = ("HIGH" if _pct_norm_r >= 75 else ("MEDIUM" if _pct_norm_r >= 50 else "LOW")) if _has_r else "—"
            _score_num_r = int(100 - _fhs_r) if _has_r else 0
            _trend_r = _phase_trends.get(_cl_r, "→")
            _tc_r = "#e74c3c" if _trend_r == "↓" else ("#27ae60" if _trend_r == "↑" else "#2c3e50")
            _rc_r = _rclr.get(_risk_r, "#999")
            _rlc_r = _rclr.get(_rely_r, "#2c3e50")
            _risk_rows += (
                f'<div style="display:flex;flex:1;align-items:center;border-bottom:1px solid #f0f4f8;min-height:0;">'
                f'<div style="flex:0.6;padding:0 4px;text-align:center;">'
                f'<span style="background:{_phase_colors.get(_cl_r,"#607d8b")};color:{"#333" if _cl_r=="B" else "white"};'
                f'padding:2px 7px;border-radius:4px;font-size:10px;font-weight:700;">{_cl_r}</span></div>'
                f'<div style="flex:1.4;padding:0 4px;text-align:center;font-size:8.5px;font-weight:700;color:{_rc_r};">{_risk_r}</div>'
                f'<div style="flex:1.2;padding:0 4px;text-align:center;font-size:8.5px;color:#2c3e50;">{_score_num_r}/100</div>'
                f'<div style="flex:1.4;padding:0 4px;text-align:center;font-size:8.5px;font-weight:700;color:{_rlc_r};">{_rely_r}</div>'
                f'<div style="flex:0.6;padding:0 4px;text-align:center;font-size:14px;color:{_tc_r};">{_trend_r}</div>'
                f'</div>'
            )
        _risk_html = (
            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;box-sizing:border-box;overflow:hidden;height:100%;display:flex;flex-direction:column;">'
            f'<div style="background:#00b8eb;color:white;text-align:center;padding:6px 8px;font-size:8.5px;font-weight:700;letter-spacing:0.5px;flex-shrink:0;">RISK ASSESSMENT — PER PHASE</div>'
            f'<div style="display:flex;background:#f0f4f8;flex-shrink:0;border-bottom:1px solid #dde3ea;">'
            f'<div style="{_th_s}flex:0.6;">PHASE</div>'
            f'<div style="{_th_s}flex:1.4;">RISK LEVEL</div>'
            f'<div style="{_th_s}flex:1.2;">RISK SCORE</div>'
            f'<div style="{_th_s}flex:1.4;">RELIABILITY</div>'
            f'<div style="{_th_s}flex:0.6;">TREND</div>'
            f'</div>'
            f'<div style="flex:1;display:flex;flex-direction:column;min-height:0;">'
            f'{_risk_rows}'
            f'</div>'
            f'</div>'
        )

        # ── Recommended Action Plan — computed from defects ──────────
        _crit_mhs_ap = list(dict.fromkeys(d["Manhole"] for d in _defects if d["Severity"] == "Abnormal"))[:5]
        _warn_mhs_ap = list(dict.fromkeys(d["Manhole"] for d in _defects if d["Severity"] == "Monitor"))[:5]
        _action_items = []
        if _crit_mhs_ap:
            _action_items.append({
                "color": "#e74c3c",
                "text": "Critical: immediate repair required within 0–3 months",
                "detail": ", ".join(_crit_mhs_ap),
            })
        if _warn_mhs_ap:
            _action_items.append({
                "color": "#e67e22",
                "text": "Warning: monitor closely & schedule follow-up inspection",
                "detail": f"{len(_warn_mhs_ap)} pts: " + ", ".join(_warn_mhs_ap),
            })
        if not _action_items:
            _action_items.append({
                "color": "#27ae60",
                "text": "All phases within normal range — no urgent action required",
                "detail": "All OK",
            })
        _action_items.append({
            "color": "#27ae60",
            "text": "Continue scheduled inspection and preventive maintenance plan",
            "detail": "Ongoing",
        })
        _act_rows = ""
        for _ai_no, _ai in enumerate(_action_items, 1):
            _detail_short = _ai["detail"].replace("MH-MTP-","").replace("MH-Z1-","").replace("MH-Z3-","")
            _act_rows += (
                f'<tr style="border-bottom:1px solid #f0f4f8;height:33%;">'
                f'<td style="padding:2px 4px;text-align:center;width:18px;vertical-align:middle;">'
                f'<div style="width:16px;height:16px;border-radius:50%;background:{_ai["color"]};margin:auto;display:flex;align-items:center;justify-content:center;font-size:8px;font-weight:700;color:white;">{_ai_no}</div></td>'
                f'<td style="padding:2px 4px;font-size:8px;color:#2c3e50;line-height:1.3;vertical-align:middle;">{_ai["text"]}</td>'
                f'<td style="padding:2px 4px;font-size:8px;color:#555;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:90px;vertical-align:middle;" title="{_detail_short}">{_detail_short}</td>'
                f'</tr>'
            )

        # ── Full-detail modal: one row per defect (Manhole/Zone/Issue/Cause/Action),
        # grouped under each severity tier — richer than the compact summary above.
        _crit_defects_ap = [d for d in _defects if d["Severity"] == "Abnormal"]
        _warn_defects_ap = [d for d in _defects if d["Severity"] == "Monitor"]
        _ap_tiers = [
            ("#e74c3c", "Critical: immediate repair required within 0–3 months", _crit_defects_ap),
            ("#e67e22", "Warning: monitor closely & schedule follow-up inspection", _warn_defects_ap),
        ]
        _act_rows_full = ""
        _ai_no = 0
        for _tier_color, _tier_text, _tier_defects in _ap_tiers:
            if not _tier_defects:
                continue
            _ai_no += 1
            _act_rows_full += (
                f'<tr style="background:#f7f9fc;border-bottom:1px solid #dde3ea;">'
                f'<td style="padding:6px 8px;text-align:center;vertical-align:middle;">'
                f'<div style="width:22px;height:22px;border-radius:50%;background:{_tier_color};margin:auto;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;color:white;">{_ai_no}</div></td>'
                f'<td colspan="5" style="padding:6px 8px;font-size:11px;font-weight:700;color:#2c3e50;">{_tier_text} ({len(_tier_defects)} item(s))</td>'
                f'</tr>'
            )
            for _d in _tier_defects:
                _act_rows_full += (
                    f'<tr style="border-bottom:1px solid #f0f4f8;">'
                    f'<td></td>'
                    f'<td style="padding:5px 8px;font-size:11px;color:#2c3e50;font-weight:600;">{_d["Manhole"]}</td>'
                    f'<td style="padding:5px 8px;font-size:11px;color:#555;">{_d["Zone"]}</td>'
                    f'<td style="padding:5px 8px;font-size:11px;color:#555;">{_d["Issue"]}{(" (" + _d["Value"] + ")") if _d.get("Value") else ""}</td>'
                    f'<td style="padding:5px 8px;font-size:11px;color:#666;">{_d["Cause"]}</td>'
                    f'<td style="padding:5px 8px;font-size:11px;color:#2980b9;">{_d["Action"]}</td>'
                    f'</tr>'
                )
        _ai_no += 1
        _act_rows_full += (
            f'<tr style="background:#f7f9fc;border-bottom:1px solid #dde3ea;">'
            f'<td style="padding:6px 8px;text-align:center;vertical-align:middle;">'
            f'<div style="width:22px;height:22px;border-radius:50%;background:#27ae60;margin:auto;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;color:white;">{_ai_no}</div></td>'
            f'<td colspan="5" style="padding:6px 8px;font-size:11px;font-weight:700;color:#2c3e50;">'
            f'{"All phases within normal range — no urgent action required" if not (_crit_defects_ap or _warn_defects_ap) else "Continue scheduled inspection and preventive maintenance plan"}</td>'
            f'</tr>'
        )
        _act_full_html = (
            f'<table style="width:100%;border-collapse:collapse;font-family:sans-serif;">'
            f'<thead><tr style="background:#f0f4f8;">'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:center;border-bottom:2px solid #dde3ea;width:36px;">#</th>'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #dde3ea;">Manhole</th>'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #dde3ea;">Zone</th>'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #dde3ea;">Issue</th>'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #dde3ea;">Cause</th>'
            f'<th style="padding:6px 8px;font-size:10px;color:#555;font-weight:700;text-align:left;border-bottom:2px solid #dde3ea;">Recommended Action</th>'
            f'</tr></thead>'
            f'<tbody>{_act_rows_full}</tbody>'
            f'</table>'
        )
        _action_html = (
            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;box-sizing:border-box;overflow:hidden;height:100%;display:flex;flex-direction:column;">'
            f'<div id="ug-ap-hdr" style="background:#00b8eb;color:white;text-align:center;padding:5px 8px;font-size:8.5px;font-weight:700;letter-spacing:0.5px;flex-shrink:0;cursor:pointer;user-select:none;" title="Click to view full list">RECOMMENDED ACTION PLAN (SUMMARY) ▸</div>'
            f'<div style="flex:1;overflow:auto;min-height:0;">'
            f'<table style="width:100%;height:100%;border-collapse:collapse;">'
            f'<tbody>{_act_rows}</tbody>'
            f'</table>'
            f'</div>'
            f'</div>'
        )

        # ── Defect table rows ────────────────────────────────────────
        _sev_order = {"Abnormal": 0, "Monitor": 1}
        _defects_sorted = sorted(_defects, key=lambda x: (_sev_order.get(x["Severity"], 2), x.get("Zone",""), x["Phase"], x["Manhole"]))
        for _i_d, _d in enumerate(_defects_sorted, 1):
            _d["No"] = _i_d
        _def_rows = ""
        _TD_TRUNC = "padding:2px 6px;font-size:8px;white-space:nowrap;"
        for _d in _defects_sorted:
            _sc = "#e74c3c" if _d["Severity"]=="Abnormal" else "#e67e22"
            _mh_d = re.sub(r"MH-[A-Za-z0-9]+-", "", str(_d["Manhole"]))
            _def_rows += (
                f'<tr style="border-bottom:1px solid #f5f5f5;">'
                f'<td style="padding:2px 3px;font-size:8px;text-align:center;white-space:nowrap;">{_d["No"]}</td>'
                f'<td style="padding:2px 3px;text-align:center;white-space:nowrap;">'
                f'<span style="background:{_phase_colors.get(str(_d["Phase"]),"#607d8b")};'
                f'color:{"#333" if _d["Phase"]=="B" else "white"};'
                f'padding:1px 5px;border-radius:4px;font-size:8px;font-weight:700;">{_d["Phase"]}</span></td>'
                f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;color:#555;">{_d.get("Zone","")}</td>'
                f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;">{_mh_d}</td>'
                f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;">{_d["Issue"]}'
                f'{(" &middot; " + _d["Value"]) if _d.get("Value") else ""}</td>'
                f'<td style="padding:2px 3px;text-align:center;white-space:nowrap;">'
                f'<span style="background:{_sc};color:white;padding:1px 4px;border-radius:4px;'
                f'font-size:8px;font-weight:700;">{_d["Severity"].upper()}</span></td>'
                f'<td style="{_TD_TRUNC}color:#666;" title="{_d["Cause"]}">{_d["Cause"]}</td>'
                f'<td style="{_TD_TRUNC}color:#2980b9;" title="{_d["Action"]}">{_d["Action"]}</td>'
                f'</tr>'
            )
        if not _def_rows:
            _sample_defects = [
                {"No":1,"Circuit":"A","Manhole":"MH-SB-A1-03","Issue":"IR Abnormal",    "Severity":"Abnormal","Cause":"Insulation degradation",      "Action":"PD test & full cable replacement"},
                {"No":2,"Circuit":"A","Manhole":"MH-SB-A2-11","Issue":"PD Monitor",     "Severity":"Monitor", "Cause":"Partial discharge increasing",  "Action":"Monitor & schedule PD test"},
                {"No":3,"Circuit":"B","Manhole":"MH-SB-B1-07","Issue":"Link Box Monitor","Severity":"Monitor","Cause":"Moisture ingress suspected",    "Action":"Inspect link box & reseal"},
                {"No":4,"Circuit":"B","Manhole":"MH-SB-B3-15","Issue":"IR Monitor",     "Severity":"Monitor", "Cause":"Aged insulation",               "Action":"Thermal imaging & retest"},
                {"No":5,"Circuit":"C","Manhole":"MH-SB-C2-04","Issue":"PD Abnormal",    "Severity":"Abnormal","Cause":"Void in insulation",            "Action":"Immediate PD test & repair"},
                {"No":6,"Circuit":"C","Manhole":"MH-SB-C4-09","Issue":"Current Monitor","Severity":"Monitor", "Cause":"Load imbalance detected",       "Action":"Check connections & balance load"},
            ]
            for _sd in _sample_defects:
                _sc2 = "#e74c3c" if _sd["Severity"]=="Abnormal" else "#e67e22"
                _mh_d2 = re.sub(r"MH-[A-Za-z0-9]+-", "", str(_sd["Manhole"]))
                _def_rows += (
                    f'<tr style="border-bottom:1px solid #f5f5f5;">'
                    f'<td style="padding:2px 3px;font-size:8px;text-align:center;white-space:nowrap;">{_sd["No"]}</td>'
                    f'<td style="padding:2px 3px;font-size:8px;font-weight:700;white-space:nowrap;">{_sd["Circuit"]}</td>'
                    f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;color:#555;">{_sd.get("Zone","-")}</td>'
                    f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;">{_mh_d2}</td>'
                    f'<td style="padding:2px 3px;font-size:8px;white-space:nowrap;">{_sd["Issue"]}</td>'
                    f'<td style="padding:2px 3px;text-align:center;white-space:nowrap;">'
                    f'<span style="background:{_sc2};color:white;padding:1px 4px;border-radius:4px;'
                    f'font-size:8px;font-weight:700;">{_sd["Severity"].upper()}</span></td>'
                    f'<td style="{_TD_TRUNC}color:#666;" title="{_sd["Cause"]}">{_sd["Cause"]}</td>'
                    f'<td style="{_TD_TRUNC}color:#2980b9;" title="{_sd["Action"]}">{_sd["Action"]}</td>'
                    f'</tr>'
                )

        # ── Full-detail popup table (all columns, full text, measured values) ──
        _dfh_rows = ""
        for _d in _defects_sorted:
            _scf = "#e74c3c" if _d["Severity"]=="Abnormal" else "#e67e22"
            _dfh_rows += (
                f'<tr style="border-bottom:1px solid #eee;">'
                f'<td style="padding:6px 8px;font-size:11px;text-align:center;">{_d["No"]}</td>'
                f'<td style="padding:6px 8px;font-size:11px;text-align:center;font-weight:700;">{_d["Phase"]}</td>'
                f'<td style="padding:6px 8px;font-size:11px;">{_d.get("Zone","")}</td>'
                f'<td style="padding:6px 8px;font-size:11px;">{_d.get("Manhole","")}</td>'
                f'<td style="padding:6px 8px;font-size:11px;">{_d["Issue"]}</td>'
                f'<td style="padding:6px 8px;font-size:11px;font-weight:700;color:#c0392b;white-space:nowrap;">{_d.get("Value","")}</td>'
                f'<td style="padding:6px 8px;text-align:center;"><span style="background:{_scf};color:white;'
                f'padding:2px 8px;border-radius:4px;font-size:10px;font-weight:700;">{_d["Severity"].upper()}</span></td>'
                f'<td style="padding:6px 8px;font-size:11px;color:#555;">{_d["Cause"]}</td>'
                f'<td style="padding:6px 8px;font-size:11px;color:#2980b9;">{_d["Action"]}</td>'
                f'</tr>'
            )
        if not _dfh_rows:
            _dfh_rows = ('<tr><td colspan="9" style="padding:16px;text-align:center;color:#999;'
                         'font-size:12px;">No defects found — all assets Normal.</td></tr>')
        _n_crit_d = sum(1 for _d in _defects_sorted if _d["Severity"]=="Abnormal")
        _n_warn_d = sum(1 for _d in _defects_sorted if _d["Severity"]=="Monitor")
        _dfh_th = ("padding:8px;font-size:10px;color:#555;font-weight:700;border-bottom:2px solid #dde3ea;"
                   "text-transform:uppercase;letter-spacing:0.3px;")
        _defect_full_html = (
            f'<div style="font-family:sans-serif;">'
            f'<div style="margin-bottom:10px;font-size:12px;color:#555;">'
            f'<b style="color:#c0392b;">{_n_crit_d} Critical</b> &nbsp;&middot;&nbsp; '
            f'<b style="color:#e67e22;">{_n_warn_d} Warning</b> &nbsp;&middot;&nbsp; '
            f'{len(_defects_sorted)} total defects across the system</div>'
            f'<table style="width:100%;border-collapse:collapse;">'
            f'<thead><tr style="background:#f0f4f8;">'
            f'<th style="{_dfh_th}text-align:center;">No</th>'
            f'<th style="{_dfh_th}text-align:center;">Core</th>'
            f'<th style="{_dfh_th}text-align:left;">Zone</th>'
            f'<th style="{_dfh_th}text-align:left;">Manhole</th>'
            f'<th style="{_dfh_th}text-align:left;">Issue</th>'
            f'<th style="{_dfh_th}text-align:left;">Measured</th>'
            f'<th style="{_dfh_th}text-align:center;">Severity</th>'
            f'<th style="{_dfh_th}text-align:left;">Cause</th>'
            f'<th style="{_dfh_th}text-align:left;">Action</th>'
            f'</tr></thead><tbody>{_dfh_rows}</tbody></table></div>'
        )



        # ════════════════════════════════════════════════════════════
        # RENDER: 4-row dashboard (Rows 1-3 as HTML, Row 4 with map)
        # ════════════════════════════════════════════════════════════
        _S  = "font-family:sans-serif;"
        _TH = "padding:4px 5px;font-size:7.5px;color:#555;font-weight:700;text-align:left;border-bottom:1px solid #dde3ea;letter-spacing:0.3px;white-space:nowrap;overflow:hidden;"
        _TD = "padding:3px 5px;font-size:9px;border-bottom:1px solid #f0f0f0;vertical-align:middle;"
        _BX = ("background:white;border:1px solid #dde3ea;border-radius:5px;"
               "padding:0 8px 5px 8px;height:100%;box-sizing:border-box;")
        _SEC= ("display:block;font-size:8.5px;font-weight:700;color:white;letter-spacing:0.5px;"
               "text-transform:uppercase;text-align:center;"
               "background:#00b8eb;padding:5px 8px;margin:0 -8px 6px -8px;border-radius:4px 4px 0 0;")

        # HEADER
        _head_html = (
            f'<div style="{_S}background:linear-gradient(135deg,#0d47a1 0%,#1976d2 100%);'
            f'color:white;padding:6px 14px;border-radius:5px;'
            f'display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">'
            f'<div>'
            f'<div style="font-size:13px;font-weight:700;letter-spacing:0.5px;">'
            f'UNDERGROUND CABLE ROUTE FEEDER SUMMARY – 115 kV</div>'
            f'<div style="font-size:9px;color:white;margin-top:1px;">'
            f'Global Power Synergy Public Company Limited (GPSC)</div>'
            f'</div>'
            f'<div style="text-align:right;font-size:10px;color:white;white-space:nowrap;">'
            f'SUBSTATION: XX &nbsp;|&nbsp; SYSTEM: 3Ø 3W<br>'
            f'<span style="color:white;font-weight:600;">{_today_str}</span>'
            f'</div></div>'
        )

        # ROW 1: KPI cards + Gauge + Test Summary
        _icon_dir = os.path.join(os.path.dirname(__file__), "..", "assets", "icons")
        _ico_mh   = _b64_img(os.path.join(_icon_dir, "letter-m.png"),   18)
        _ico_jt   = _b64_img(os.path.join(_icon_dir, "link.png"),       18)
        _ico_rt   = _b64_img(os.path.join(_icon_dir, "distance.png"),   18)
        _ico_cr   = _b64_img(os.path.join(_icon_dir, "error.png"),      18)
        _ico_wn   = _b64_img(os.path.join(_icon_dir, "caution.png"),    18)
        _ico_ck   = '<span style="font-size:15px;color:white;line-height:1;font-weight:900;">✓</span>'
        _ico_ed   = _b64_img(os.path.join(_icon_dir, "pen.png"),        18)

        def _kpi(v, lbl, icon="", circle_bg="#111", bg="#cce8e8", fg="#111", lbl_color="#555", raw_icon=False):
            if raw_icon:
                # Icon already has its own color/shape — display as-is, no circle wrapper
                _ico_content = icon.replace(' width="18" height="18"', ' width="34" height="34"') \
                                   .replace('style="display:block;margin:0 auto 2px;"', 'style="display:block;"')
                _left = (f'<div style="width:38px;height:38px;min-width:38px;'
                         f'display:flex;align-items:center;justify-content:center;">{_ico_content}</div>')
            else:
                # Flat icon — wrap in colored circle and invert to white
                _ico = icon.replace('style="display:block;margin:0 auto 2px;"',
                                    'style="display:block;filter:brightness(0) invert(1);"') if icon else ""
                _left = (f'<div style="width:38px;height:38px;min-width:38px;border-radius:50%;background:{circle_bg};'
                         f'display:flex;align-items:center;justify-content:center;'
                         f'box-shadow:0 2px 5px rgba(0,0,0,0.25);">{_ico}</div>')
            return (
                f'<div style="background:{bg};border-radius:50px;padding:4px 14px 4px 4px;'
                f'display:flex;align-items:center;gap:9px;'
                f'width:100%;height:100%;box-sizing:border-box;overflow:hidden;'
                f'box-shadow:0 2px 6px rgba(0,0,0,0.08);">'
                f'{_left}'
                f'<div style="flex:1;font-size:13px;font-weight:600;color:{lbl_color};white-space:nowrap;letter-spacing:0.3px;">{lbl}</div>'
                f'<div style="font-size:16px;font-weight:800;color:{fg};white-space:nowrap;">{v}</div>'
                f'</div>'
            )

        _kpis = (
            f'<div style="display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:58px 58px;'
            f'gap:5px;width:100%;height:100%;align-content:center;justify-content:center;box-sizing:border-box;">'
            f'{_kpi(_total,               "Manholes",_ico_mh,"#222","#daf0f0","#1a6ea8","#777",True)}'
            f'{_kpi(_joints,              "Joints",  _ico_jt,"#8e44ad","#daf0f0","#8e44ad","#777",False)}'
            f'{_kpi(f"{_route_km:.1f}","Route km", _ico_rt,"#16a085","#daf0f0","#16a085","#777",False)}'
            f'{_kpi(_abnorm,"Critical",_ico_cr,"#e74c3c","#fdecea","#c0392b","#e74c3c",True)}'
            f'{_kpi(_monit, "Warning", _ico_wn,"#e67e22","#fef9e7","#d35400","#e67e22",True)}'
            f'{_kpi(_normal,"Normal",  _ico_ck,"#27ae60","#eafaf1","#1e8449","#27ae60",False)}'
            f'</div>'
        )
        _ch_box = (
            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;box-sizing:border-box;overflow:hidden;height:100%;display:flex;flex-direction:column;">'
            f'<div id="ug-ch-hdr" style="background:#00b8eb;color:white;text-align:center;padding:5px 8px;font-size:8.5px;font-weight:700;letter-spacing:0.5px;text-transform:uppercase;flex-shrink:0;cursor:pointer;user-select:none;" title="Click to view Zone Breakdown">Phase Health Summary ▸</div>'
            f'<div style="flex:1;overflow:hidden;display:flex;flex-direction:column;">'
            f'<table style="width:100%;height:100%;border-collapse:collapse;">'
            f'<thead style="flex-shrink:0;"><tr style="background:#f0f4f8;">'
            f'<th style="{_TH}text-align:center;">Phase</th>'
            f'<th style="{_TH}text-align:center;">Health</th>'
            f'<th style="{_TH}text-align:center;">Score</th>'
            f'<th style="{_TH}text-align:center;">Risk</th>'
            f'<th style="{_TH}text-align:center;">Status</th>'
            f'</tr></thead>'
            f'<tbody>{_ch_html}</tbody>'
            f'</table>'
            f'</div>'
            f'</div>'
        )
        # ── Mini Risk Matrix ─────────────────────────────────────────
        if "_hi_like" not in st.session_state and _db_connected:
            _db_hi = db.get_latest_health_scores()
            if _db_hi:
                st.session_state["_hi_like"] = _db_hi.get("likelihood", [1]*6)
                st.session_state["_hi_cons"] = _db_hi.get("consequence", [3,4,4,5,3,2])
        # Risk matrix: each dot is a MANHOLE, placed by likelihood (from its
        # condition Health Index) × consequence (asset criticality) — identical
        # to the Health Index page. (Previously this plotted the old 6-component
        # model, incl. a no-data "Spare Part" stuck at Critical, so the two
        # matrices disagreed.)
        try:
            _ov_rpts = db.get_manhole_risk_points(None) if _db_connected else []
        except Exception:
            _ov_rpts = []
        def _ov_band_color(_hi):
            return ("#2ea44f" if _hi >= 70 else "#ffc107" if _hi >= 50
                    else "#fd7e14" if _hi >= 30 else "#dc3545")
        _ov_mc  = {5:["Medium","High","High","Critical","Critical"],
                   4:["Medium","Medium","High","High","Critical"],
                   3:["Low","Medium","Medium","High","High"],
                   2:["Low","Low","Medium","Medium","High"],
                   1:["Low","Low","Low","Medium","Medium"]}
        _ov_bgc = {"Low":"#2ea44f","Medium":"#ffc107","High":"#fd7e14","Critical":"#dc3545"}
        _cw2, _ch2 = 26, 22
        _ox2, _oy2 = 22, 16
        _sw2 = _ox2 + 5*_cw2 + 2
        _sh2 = _oy2 + 5*_ch2 + 14
        _msvg = [f'<svg width="{_sw2}" height="{_sh2}" xmlns="http://www.w3.org/2000/svg">']
        _cell_items = {}
        for _p in _ov_rpts:
            _lp, _cp = _p.get("likelihood"), _p.get("consequence")
            if _lp and _cp and 1 <= _lp <= 5 and 1 <= _cp <= 5:
                _cell_items.setdefault((_lp, _cp), []).append(_p)
        def _ov_cell_tip(_items, _r, _c):
            _t = f"L:{_r} C:{_c} — {_ov_mc[_r][_c-1]}"
            if _items:
                _t += "&#10;" + "&#10;".join(f"• {_n['name']} (HI {_n['hi']:.0f})" for _n in _items[:12])
                if len(_items) > 12:
                    _t += f"&#10;… +{len(_items)-12} more"
            return _t
        for _r2m in range(5, 0, -1):
            for _c2m in range(1, 6):
                _x2 = _ox2 + (_c2m-1)*_cw2; _y2 = _oy2 + (5-_r2m)*_ch2
                _risk_lbl = _ov_mc[_r2m][_c2m-1]
                _cell_tip = _ov_cell_tip(_cell_items.get((_r2m, _c2m), []), _r2m, _c2m)
                _msvg.append(
                    f'<rect x="{_x2}" y="{_y2}" width="{_cw2}" height="{_ch2}" '
                    f'fill="{_ov_bgc[_risk_lbl]}" stroke="white" stroke-width="2" style="cursor:pointer;">'
                    f'<title>{_cell_tip}</title>'
                    f'</rect>'
                )
        for _r2m in range(5, 0, -1):
            _ly2 = _oy2 + (5-_r2m)*_ch2 + _ch2//2 + 4
            _msvg.append(f'<text x="{_ox2-3}" y="{_ly2}" text-anchor="end" font-size="9" font-weight="700" fill="#555">{_r2m}</text>')
        for _c2m in range(1, 6):
            _cx2 = _ox2 + (_c2m-1)*_cw2 + _cw2//2
            _msvg.append(f'<text x="{_cx2}" y="{_oy2-3}" text-anchor="middle" font-size="9" font-weight="700" fill="#555">{_c2m}</text>')
        _msvg.append(f'<text x="{_ox2+5*_cw2//2}" y="{_sh2-1}" text-anchor="middle" font-size="8" font-weight="700" fill="#555">Consequence →</text>')
        _msvg.append(f'<text x="8" y="{_oy2+5*_ch2//2}" text-anchor="middle" font-size="8" font-weight="700" fill="#555" transform="rotate(-90,8,{_oy2+5*_ch2//2})">Likelihood</text>')
        for (_lv2, _cv2), _items2 in _cell_items.items():
            _dx2 = _ox2 + (_cv2-1)*_cw2 + _cw2//2
            _dy2 = _oy2 + (5-_lv2)*_ch2 + _ch2//2
            _dot_fill = _ov_band_color(_items2[0]["hi"]) if len(_items2) == 1 else "#37474f"
            _dot_r = 5 if len(_items2) == 1 else 7
            _msvg.append(
                f'<circle cx="{_dx2}" cy="{_dy2}" r="{_dot_r}" fill="{_dot_fill}" '
                f'stroke="white" stroke-width="1.5" style="cursor:pointer;">'
                f'<title>{_ov_cell_tip(_items2, _lv2, _cv2)}</title>'
                f'</circle>'
            )
            if len(_items2) > 1:
                _msvg.append(
                    f'<text x="{_dx2}" y="{_dy2+3}" text-anchor="middle" '
                    f'font-size="8" font-weight="700" fill="white">{len(_items2)}</text>'
                )
        _msvg.append('</svg>')
        _ov_legend2 = "".join(
            f'<span style="display:inline-flex;align-items:center;gap:2px;font-size:7px;">'
            f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;'
            f'background:{_col};border:1px solid #ccc;"></span>{_lbl}</span>'
            for _lbl, _col in [("Good","#2ea44f"),("Fair","#ffc107"),("Poor","#fd7e14"),("Critical","#dc3545")]
        )
        _mini_matrix = (
            f'<div style="display:flex;align-items:flex-start;gap:6px;">'
            f'{"".join(_msvg)}'
            f'<div style="display:flex;flex-direction:column;gap:3px;padding-top:16px;">'
            f'{_ov_legend2}'
            f'</div></div>'
        )

        _rows_html = (
            f'<div style="display:grid;grid-template-columns:1fr 1fr 160px 20% 1fr;grid-template-rows:180px 180px 150px;gap:5px;margin-bottom:4px;">'

            f'<div style="{_BX}grid-column:1/3;padding:4px;align-self:stretch;overflow:hidden;display:flex;flex-direction:column;gap:4px;">'
            f'<div style="display:flex;gap:4px;flex-shrink:0;">'
            f'<button id="ug-add-btn" style="flex:2;border:none;border-radius:50px;padding:5px 10px;cursor:pointer;'
            f'background:linear-gradient(135deg,#1a9e5c,#27ae60);color:white;font-size:10px;font-weight:700;'
            f'letter-spacing:0.5px;box-shadow:0 2px 6px rgba(39,174,96,0.35);">➕ ADD NEW INSPECTION</button>'
            f'<button id="ug-edit-btn" style="flex:1;border:none;border-radius:50px;padding:5px 10px;cursor:pointer;'
            f'background:linear-gradient(135deg,#1565c0,#2980b9);color:white;font-size:10px;font-weight:700;'
            f'letter-spacing:0.5px;box-shadow:0 2px 6px rgba(41,128,185,0.35);">✏️ Edit Data</button>'
            f'</div>'
            f'{_kpis}'
            f'</div>'

            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;padding:0 8px 5px 8px;box-sizing:border-box;align-self:stretch;overflow:hidden;display:flex;flex-direction:column;">'
            f'<div style="{_SEC}flex-shrink:0;">Route Health Index</div>'
            f'<div style="flex:1;display:flex;align-items:center;justify-content:center;">{_gauge_svg}</div>'
            f'</div>'

            f'<div style="{_BX}align-self:stretch;display:flex;flex-direction:column;align-items:center;">'
            f'<div style="{_SEC}text-align:center;width:100%;">Risk Matrix</div>'
            f'{_mini_matrix}'
            f'</div>'

            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;box-sizing:border-box;overflow:hidden;align-self:stretch;height:100%;display:flex;flex-direction:column;">'
            f'<div style="background:#00b8eb;color:white;text-align:center;padding:5px 8px;font-size:8.5px;font-weight:700;letter-spacing:0.5px;text-transform:uppercase;flex-shrink:0;">Latest Test Summary</div>'
            f'<div style="flex:1;overflow:hidden;display:flex;flex-direction:column;">'
            f'<table style="width:100%;height:100%;border-collapse:collapse;">'
            f'<thead style="flex-shrink:0;"><tr style="background:#f0f4f8;">'
            f'<th style="{_TH}">Phase</th>'
            f'<th style="{_TH}text-align:center;">IR (MΩ)</th>'
            f'<th style="{_TH}text-align:center;">PD (pC)</th>'
            f'<th style="{_TH}text-align:center;">Result</th>'
            f'</tr></thead>'
            f'<tbody>{_ts_html}</tbody>'
            f'</table>'
            f'</div>'
            f'</div>'

            f'{_ch_box}'
            f'<div style="{_BX}grid-column:2/5;height:auto;align-self:stretch;overflow:hidden;">'
            f'<div id="ug-seg-hdr" style="{_SEC}cursor:pointer;user-select:none;" title="Click to view full Segment View">Route Overview — Segment View ▸</div>'
            f'<div style="display:flex;align-items:center;gap:4px;">'
            f'<div style="flex-shrink:0;text-align:center;">'
            f'{_b64_img(os.path.join(_icon_dir,"pngtree-3d-illustration-of-electrical-substations-and-light-bulb-png-image_13321998.png"),56)}'
            f'<div style="font-size:7px;font-weight:700;color:#555;margin-top:2px;line-height:1.2;">FROM<br>SUBSTATION</div>'
            f'</div>'
            f'<div style="flex:1;min-width:0;">{_seg_html}</div>'
            f'<div style="flex-shrink:0;text-align:center;">'
            f'{_b64_img(os.path.join(_icon_dir,"High-Voltage-Transmission-Tower-Transparent-Image.png"),56)}'
            f'<div style="font-size:7px;font-weight:700;color:#555;margin-top:2px;line-height:1.2;">CUSTOMER<br>BAY</div>'
            f'</div>'
            f'</div>'
            f'</div>'

            f'<div style="background:white;border:1px solid #dde3ea;border-radius:5px;box-sizing:border-box;overflow:hidden;grid-column:5/-1;align-self:stretch;display:flex;flex-direction:column;">'
            f'<div id="ug-def-hdr" title="Click to view full detail" style="background:#00b8eb;color:white;text-align:center;padding:5px 8px;font-size:8.5px;font-weight:700;letter-spacing:0.5px;text-transform:uppercase;flex-shrink:0;cursor:pointer;user-select:none;">Defect &amp; Issue Summary &#9656;</div>'
            f'<div style="flex:1;overflow:auto;min-height:0;">'
            f'<table style="border-collapse:collapse;width:max-content;min-width:100%;">'
            f'<thead style="position:sticky;top:0;z-index:1;"><tr style="background:#f0f4f8;">'
            f'<th style="{_TH}text-align:center;">No</th>'
            f'<th style="{_TH}">Core</th>'
            f'<th style="{_TH}">Zone</th>'
            f'<th style="{_TH}">Manhole</th>'
            f'<th style="{_TH}">Issue</th>'
            f'<th style="{_TH}text-align:center;">Severity</th>'
            f'<th style="{_TH}">Cause</th>'
            f'<th style="{_TH}">Action</th>'
            f'</tr></thead>'
            f'<tbody>{_def_rows}</tbody>'
            f'</table>'
            f'</div>'
            f'</div>'

            f'<div style="grid-column:1/4;">{_crit_zoom}</div>'
            f'<div style="grid-column:4/5;">{_risk_html}</div>'
            f'<div style="grid-column:5/-1;height:100%;overflow:hidden;">{_action_html}</div>'

            f'</div>'
        )

        st.markdown(_head_html + _rows_html, unsafe_allow_html=True)

        # ── Predicted Remaining Life headline (forward-looking forecast) ─────
        if _db_connected:
            try:
                _ov_pred = db.predict_remaining_life(None)
            except Exception:
                _ov_pred = []
            _ov_fc = [p for p in _ov_pred if p.get("remaining_years") is not None]
            if _ov_fc:
                _s = _ov_fc[0]
                _sc = _s.get("confidence", "None")
                _scc = {"High": "#1e8449", "Medium": "#d35400"}.get(_sc, "#c0392b")
                _ry = _s["remaining_years"]
                _bar_bg = "#fdecea" if _ry <= 3 else "#fef9e7" if _ry <= 6 else "#eafaf1"
                _bar_fg = "#c0392b" if _ry <= 3 else "#d35400" if _ry <= 6 else "#1e8449"
                _ov_pred_html = (
                    f'<div style="background:{_bar_bg};border-radius:50px;padding:7px 18px;margin:2px 0 8px 0;'
                    f'display:flex;align-items:center;gap:12px;box-shadow:0 2px 6px rgba(0,0,0,0.08);font-family:sans-serif;">'
                    f'<span style="font-size:18px;">⏳</span>'
                    f'<span style="font-size:13px;font-weight:700;color:#555;letter-spacing:0.3px;">Soonest Predicted End of Life</span>'
                    f'<span style="font-size:15px;font-weight:800;color:{_bar_fg};">{_s["manhole"]}'
                    f'<span style="font-weight:600;color:#555;"> ({_s.get("zone") or "—"})</span></span>'
                    f'<span style="font-size:15px;font-weight:800;color:{_bar_fg};">~{_ry} yr</span>'
                    f'<span style="font-size:12px;color:#777;">HI {_s["current_hi"]} · −{_s["rate_per_year"]}/yr</span>'
                    f'<span style="margin-left:auto;font-size:11px;font-weight:700;color:{_scc};">'
                    f'{_sc} confidence</span>'
                    f'<span style="font-size:10px;color:#999;">▸ details on Health Index page</span>'
                    f'</div>'
                )
                st.markdown(_ov_pred_html, unsafe_allow_html=True)

        # GPS Mapping header style — rendered BEFORE the columns so it takes no
        # vertical space inside _r4b (which would push that card's header down and
        # misalign it with the Test Trend header). Matches the Test Trend header.
        st.markdown("""<style>
        .st-key-ov_gps_hdr{margin:-1rem -1rem 0.5rem -1rem!important;}
        .st-key-ov_gps_hdr button{background:#00b8eb!important;color:white!important;
          border:none!important;border-radius:4px 4px 0 0!important;
          padding:5px 1rem!important;min-height:0!important;height:auto!important;
          line-height:1.4!important;box-shadow:none!important;width:100%!important;}
        .st-key-ov_gps_hdr button:hover{background:#0aa0cc!important;color:white!important;}
        .st-key-ov_gps_hdr button p{font-size:8.5px!important;font-weight:700!important;
          letter-spacing:0.5px!important;text-transform:uppercase!important;
          line-height:1.4!important;margin:0!important;}
        </style>""", unsafe_allow_html=True)

        _r4a, _r4b = st.columns([5.5, 5.5])

        with _r4a:
          with st.container(border=True):
            _tt_clr = {"A": "#e74c3c", "B": "#e8a020", "C": "#2980b9"}
            # Group trend rows by circuit; rows are pre-aggregated per circuit+date by DB query
            _tt_by_ckt = {}
            for _tr in sorted(_trend_rows, key=lambda x: str(x.get("inspect_date", ""))):
                _ckey = str(_tr.get("circuit", "")).strip()
                if _ckey:
                    _tt_by_ckt.setdefault(_ckey, []).append(_tr)
            _phase_feeder = {}
            if "Phase" in _ov_df.columns and "Feeder" in _ov_df.columns:
                for _ltr_p in ["A", "B", "C"]:
                    _match_p = _ov_df.loc[_ov_df["Phase"] == _ltr_p, "Feeder"].dropna().unique().tolist()
                    if _match_p:
                        _phase_feeder[_ltr_p] = _match_p[0]
            # Use real phase->feeder mapping when manholes.phase is populated;
            # fall back to alphabetical-feeder guess only when phase data is absent.
            _phase_circuit_pairs = (
                list(_phase_feeder.items()) if _phase_feeder
                else list(zip(["A", "B", "C"], _feeders[:3]))
            )
            _tt_ir, _tt_tan, _tt_pd, _tt_dates_lbl = {}, {}, {}, None
            for _ltr_t, _fn_t in _phase_circuit_pairs:
                _trs_t = _tt_by_ckt.get(_fn_t, [])[-5:]
                if _trs_t:
                    _tt_ir[_ltr_t]  = [float(r.get("ir_value")  or 20000) for r in _trs_t]
                    _tt_tan[_ltr_t] = [float(r.get("tan_delta") or 0.06)   for r in _trs_t]
                    _tt_pd[_ltr_t]  = [float(r.get("pd_value")  or 3.0)   for r in _trs_t]
                    if _tt_dates_lbl is None:
                        try:
                            _tt_dates_lbl = [
                                datetime.strptime(str(r.get("inspect_date", ""))[:10], "%Y-%m-%d").strftime("%b %Y").upper()
                                for r in _trs_t
                            ]
                        except Exception:
                            _tt_dates_lbl = [str(r.get("inspect_date", ""))[:7] for r in _trs_t]
            if _tt_ir:
                _tt_demo  = {"ir": _tt_ir, "tan": _tt_tan, "pd": _tt_pd}
                _tt_dates = _tt_dates_lbl or ["T1", "T2", "T3", "T4", "T5"]
            else:
                _tt_dates = ["DEC 2023", "FEB 2024", "MAY 2024", "AUG 2024", "NOV 2024"]
                _tt_demo  = {
                    "ir":  {"A": [25000, 22000, 18000, 15000, 12000],
                            "B": [ 5000,  4800,  4500,  4200,  3800],
                            "C": [  800,   760,   720,   680,   640]},
                    "tan": {"A": [0.18, 0.17, 0.15, 0.13, 0.11],
                            "B": [0.12, 0.11, 0.10, 0.09, 0.08],
                            "C": [0.060, 0.055, 0.050, 0.047, 0.044]},
                    "pd":  {"A": [15, 22, 35, 52, 75],
                            "B": [ 6,  8, 10, 13, 16],
                            "C": [ 1, 1.4, 1.8, 2.2, 2.8]},
                }

            st.markdown(
                f'<div style="display:block;font-size:8.5px;font-weight:700;color:white;letter-spacing:0.5px;text-transform:uppercase;text-align:center;background:#00b8eb;padding:5px 1rem;margin:-1rem -1rem 0.5rem -1rem;border-radius:4px 4px 0 0;">Test Trend (Latest)</div>',
                unsafe_allow_html=True,
            )
            _tt_fig = make_subplots(
                rows=1, cols=3,
                subplot_titles=["IR (MΩ) @10kV", "VLF / TAN δ", "PD (pC) @1.5×Uo"],
                horizontal_spacing=0.08,
            )
            _ylog  = dict(showgrid=True, gridcolor="#dde3ea", gridwidth=0.7,
                          zeroline=False, tickfont=dict(size=9), type="log")
            _ylin  = dict(showgrid=True, gridcolor="#dde3ea", gridwidth=0.7,
                          zeroline=False, tickfont=dict(size=9), rangemode="tozero")
            _xaxis_cfg = dict(showgrid=True, gridcolor="#dde3ea", gridwidth=0.7,
                              tickfont=dict(size=9))
            _y_cfgs = {"ir": _ylog, "tan": _ylin, "pd": _ylog}
            for _ci, (_metric, _col_idx) in enumerate(
                    [("ir", 1), ("tan", 2), ("pd", 3)]):
                for _ltr in ["A", "B", "C"]:
                    _pts = _tt_demo[_metric].get(_ltr)
                    if not _pts:
                        continue
                    _tt_fig.add_trace(go.Scatter(
                        x=_tt_dates, y=_pts,
                        name=f"Phase {_ltr}",
                        mode="lines+markers",
                        line=dict(color=_tt_clr[_ltr], width=2),
                        marker=dict(size=5),
                        legendgroup=_ltr,
                        showlegend=(_col_idx == 1),
                    ), row=1, col=_col_idx)
            _tt_fig.update_yaxes(**_ylog,  row=1, col=1)
            _tt_fig.update_yaxes(**_ylin,  row=1, col=2)
            _tt_fig.update_yaxes(**_ylog,  row=1, col=3)
            _tt_fig.update_xaxes(**_xaxis_cfg)
            _tt_fig.update_layout(
                height=214,
                margin=dict(l=40, r=90, t=28, b=20),
                paper_bgcolor="white",
                plot_bgcolor="#f8f9fa",
                legend=dict(
                    orientation="v",
                    x=1.01, y=0.5,
                    xanchor="left", yanchor="middle",
                    font=dict(size=7),
                    bgcolor="rgba(255,255,255,0.85)",
                    bordercolor="#dde3ea",
                    borderwidth=1,
                    itemsizing="constant",
                    itemwidth=30,
                    tracegroupgap=4,
                ),
                font=dict(size=10),
            )
            _tt_fig.update_annotations(font_size=10)
            st.plotly_chart(_tt_fig, use_container_width=True, config={
                "scrollZoom": True,
                "displayModeBar": False,  # was True — the toolbar overlapped the 3rd chart's title
                "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
                "displaylogo": False,
            })

        with _r4b:
            with st.container(border=True):
                # ── Header (native button → reliable navigation on all devices) ──
                if st.button("Manhole GPS Mapping ▸", key="ov_gps_hdr",
                             use_container_width=True, help="Open full Manhole GPS Mapping"):
                    _goto("Manhole GPS Mapping")
                

                
                # ── Load data ─────────────────────────────────────────
                _ov_db_ok = db.is_connected()
                _ov_df_all = db.get_manholes_df() if _ov_db_ok else zone_data.get_default_manholes_df()
                _ov_zone_names = [z for z in zone_data.get_zone_names()[1:] if z not in zone_data.FEEDERS]
                if "zone_multiselect" not in st.session_state:
                    st.session_state["zone_multiselect"] = _ov_zone_names[:]
                
                st.session_state["ov_all_mh_names"] = sorted(_ov_df_all["Name"].dropna().unique().tolist()) if not _ov_df_all.empty and "Name" in _ov_df_all.columns else []

                _ov_sel_zones = st.session_state.get("zone_multiselect", _ov_zone_names)
                if _ov_sel_zones and not _ov_df_all.empty:
                    _ov_df_map = _ov_df_all[_ov_df_all["Zone"].isin(_ov_sel_zones)].reset_index(drop=True) if "Zone" in _ov_df_all.columns else _ov_df_all.copy()
                else:
                    _ov_df_map = _ov_df_all.iloc[0:0].copy()

                _ov_df_for_map = _ov_df_map

                _ov_df_to_use = _ov_df_for_map  # respect the shared zone filter (synced with GPS Mapping tab)

                if "ov_save_msg" in st.session_state:
                    st.success(st.session_state.pop("ov_save_msg"))

                # ── Build map ─────────────────────────────────────────
                _ov_zline_colors = {"Zone 1":"#e74c3c","Zone 2":"#3498db","Zone 3":"#2ecc71",
                                    "Zone 4":"#f39c12","Zone 5":"#9b59b6","Zone 6":"#1abc9c",
                                    "Zone 7":"#e67e22","Zone 8":"#34495e","Zone 9":"#e91e63"}
                _ov_phase_colors = {"A":"#dc3545","B":"#ffc107","C":"#2196f3"}
                _ov_badge_colors = {"Normal":"#2ea44f","Monitor":"#ffc107","Abnormal":"#dc3545"}
                _ov_fallback = ["#c0392b","#2980b9","#27ae60","#d35400","#8e44ad",
                                "#16a085","#f1c40f","#7f8c8d","#e91e63","#00bcd4"]

                if _ov_df_to_use.empty or "Latitude" not in _ov_df_to_use.columns:
                    _ov_valid = pd.DataFrame()
                else:
                    _ov_df_to_use["Latitude"] = pd.to_numeric(_ov_df_to_use["Latitude"], errors='coerce')
                    _ov_df_to_use["Longitude"] = pd.to_numeric(_ov_df_to_use["Longitude"], errors='coerce')
                    _ov_valid = _ov_df_to_use[
                        pd.notna(_ov_df_to_use["Latitude"]) & pd.notna(_ov_df_to_use["Longitude"]) &
                        (_ov_df_to_use["Latitude"] != 0.0) &
                        (_ov_df_to_use["Longitude"] != 0.0)
                    ].copy()

                if _ov_valid.empty:
                    st.info("No GPS data.")
                else:
                    _ov_sel_name = st.session_state.get("map_search_name")
                    _ov_found = None
                    if _ov_sel_name and "Name" in _ov_valid.columns:
                        _ov_match = _ov_valid[_ov_valid["Name"] == _ov_sel_name]
                        if not _ov_match.empty: _ov_found = _ov_match.iloc[0]

                    if _ov_found is not None:
                        _ov_center = ([float(_ov_found["Latitude"]), float(_ov_found["Longitude"])], 17)
                    else:
                        _ov_center = ([_ov_valid["Latitude"].mean(), _ov_valid["Longitude"].mean()], 15)
                    _ov_m = folium.Map(location=_ov_center[0], zoom_start=_ov_center[1], control_scale=True)
                    _ov_m.get_root().html.add_child(folium.Element("""<style>
    @keyframes mh-found-pulse{0%{transform:translate(-50%,-50%) scale(0.6);opacity:0.9}70%{transform:translate(-50%,-50%) scale(1.6);opacity:0}100%{transform:translate(-50%,-50%) scale(0.6);opacity:0}}
    .mh-found-ring{position:absolute;top:50%;left:50%;width:52px;height:52px;border-radius:50%;background:radial-gradient(circle,rgba(40,200,100,.8) 0%,rgba(20,160,60,.35) 45%,transparent 70%);animation:mh-found-pulse 1.6s ease-out infinite}
    .mh-found-ring-delay{animation-delay:.8s}</style>"""))

                    _ov_lines_df = _ov_valid.copy()
                    _ov_allowed = set()
                    if st.session_state.get("map_filter_normal",  True): _ov_allowed.add("Normal")
                    if st.session_state.get("map_filter_monitor", True): _ov_allowed.add("Monitor")
                    if st.session_state.get("map_filter_abnormal",  True): _ov_allowed.add("Abnormal")
                    if "Status" in _ov_valid.columns:
                        _ov_valid = _ov_valid[_ov_valid["Status"].isin(_ov_allowed)]

                    _map_show_icons  = st.session_state.get("map_show_icons",  True)
                    _map_show_zone_labels = st.session_state.get("map_show_zone_labels", True)
                    _ov_marker_layer = folium.FeatureGroup(name="Manholes")
                    if _map_show_icons: _ov_marker_layer.add_to(_ov_m)

                    _ov_mh_issues = {}
                    if _ov_db_ok:
                        try:
                            _ov_conn = db.get_connection()
                            if _ov_conn:
                                _ov_cur = _ov_conn.cursor(dictionary=True)
                                _ov_cur.execute("""SELECT i.* FROM inspections i INNER JOIN (SELECT manhole_name,MAX(id) AS mid FROM inspections GROUP BY manhole_name) l ON i.manhole_name=l.manhole_name AND i.id=l.mid""")
                                _ov_BAD = {"Monitor","Abnormal"}
                                _ov_FIELDS = [
                                    ("overall_status","Overall"),
                                    ("ir_status_a","IR-A"),("ir_status_b","IR-B"),("ir_status_c","IR-C"),
                                    ("pd_status_a","PD-A"),("pd_status_b","PD-B"),("pd_status_c","PD-C"),
                                    ("link_box_a","LBox-A"),("link_box_b","LBox-B"),("link_box_c","LBox-C"),
                                    ("current_a","Cur-A"),("current_b","Cur-B"),("current_c","Cur-C"),
                                ]
                                _ov_mh_issues = {r["manhole_name"]:[(lbl,r[f]) for f,lbl in _ov_FIELDS if r.get(f) in _ov_BAD] for r in _ov_cur.fetchall()}
                                _ov_conn.close()
                        except Exception: pass

                    # Cross-phase health lookup for Overview map
                    _ov_phase_map = {}
                    for _, _opr in _ov_lines_df.iterrows():
                        _opn = str(_opr.get("Name", ""))
                        _opm_b = re.match(r"(.*)-([A-C])-(\d+)$", _opn)
                        if _opm_b:
                            _oppfx, _opph, _opnum = _opm_b.group(1), _opm_b.group(2), _opm_b.group(3)
                            _opgrp = f"{_oppfx}-{_opnum}"
                            _ophv = _opr.get("Health Score", 0.0)
                            _ophs = float(_ophv) if _ophv not in ("", None) and not pd.isna(_ophv) else 0.0
                            _ov_phase_map.setdefault(_opgrp, {})[_opph] = {
                                "status": str(_opr.get("Status", "Normal")),
                                "health": _ophs,
                            }

                    # Perpendicular offset so Phase A/B/C lines are visible side-by-side
                    def _ov_offset_coords(coords, offset_m):
                        """Shift a polyline perpendicularly by offset_m metres (+ = left of direction)."""
                        if abs(offset_m) < 0.01 or len(coords) < 2:
                            return coords
                        _cos = math.cos(math.radians(sum(c[0] for c in coords) / len(coords)))
                        result = []
                        n = len(coords)
                        for i in range(n):
                            lat, lon = coords[i][0], coords[i][1]
                            if i == 0:
                                dlat, dlon = coords[1][0]-lat, coords[1][1]-lon
                            elif i == n-1:
                                dlat, dlon = lat-coords[i-1][0], lon-coords[i-1][1]
                            else:
                                dlat, dlon = coords[i+1][0]-coords[i-1][0], coords[i+1][1]-coords[i-1][1]
                            dy_m = dlat * 111000.0
                            dx_m = dlon * 111000.0 * _cos
                            seg_m = math.sqrt(dy_m**2 + dx_m**2)
                            if seg_m < 1e-6:
                                result.append([lat, lon])
                                continue
                            # 90° CCW perpendicular in degree offsets
                            result.append([
                                lat + (-dx_m / seg_m) * offset_m / 111000.0,
                                lon + (dy_m  / seg_m) * offset_m / (111000.0 * _cos),
                            ])
                        return result

                    _ov_ph_offsets = {"A": 5.0, "B": 0.0, "C": -5.0}

                    for _ovz in (sorted(_ov_valid["Zone"].unique()) if "Zone" in _ov_valid.columns else []):
                        _ovz_df      = _ov_valid[_ov_valid["Zone"]==_ovz] if "Zone" in _ov_valid.columns else _ov_valid
                        _ovz_lines   = _ov_lines_df[_ov_lines_df["Zone"]==_ovz] if "Zone" in _ov_lines_df.columns else _ov_lines_df
                        # Order manholes along the route by the trailing number in
                        # their name so the line follows the cable path in sequence
                        # (otherwise it drew a segment from the first to the last).
                        if "Name" in _ovz_lines.columns and not _ovz_lines.empty:
                            _ovz_lines = _ovz_lines.assign(_seq=_ovz_lines["Name"].map(
                                lambda _n: int(re.search(r"(\d+)$", str(_n)).group(1)) if re.search(r"(\d+)$", str(_n)) else 0
                            )).sort_values((["Feeder"] if "Feeder" in _ovz_lines.columns else []) + ["_seq"])
                        _ovz_coords  = []
                        _ovf_coords, _ovf_phase = {}, {}
                        _ovz_statuses = _ovz_lines["Status"].tolist() if "Status" in _ovz_lines.columns else ["Normal"]
                        _ovz_status   = "Abnormal" if "Abnormal" in _ovz_statuses else ("Monitor" if "Monitor" in _ovz_statuses else "Normal")

                        for _, _ovr in _ovz_lines.iterrows():
                            _ovlat, _ovlon = float(_ovr["Latitude"]), float(_ovr["Longitude"])
                            _ovz_coords.append([_ovlat, _ovlon])
                            _ovfk = str(_ovr.get("Feeder","")).strip() or _ovz
                            _ovf_coords.setdefault(_ovfk,[]).append([_ovlat,_ovlon])
                            if _ovfk not in _ovf_phase: _ovf_phase[_ovfk] = str(_ovr.get("Phase","")).strip().upper()

                        for _, _ovr in _ovz_df.iterrows():
                            _ovlat, _ovlon = float(_ovr["Latitude"]), float(_ovr["Longitude"])
                            _ovst   = str(_ovr.get("Status","Normal"))
                            _ovhs_val = _ovr.get("Health Score", 0.0)
                            _ovhs   = float(_ovhs_val) if not pd.isna(_ovhs_val) and _ovhs_val != "" else 0.0
                            _ovli   = str(_ovr.get("Last Inspected","")) or "Not inspected"
                            _ovbc   = _ov_badge_colors.get(_ovst,"#2ea44f")
                            _ovhj   = int(_ovr.get("Has Joint",0)) if _ovr.get("Has Joint") not in ("",None) else 0
                            _ovfv   = str(_ovr.get("Feeder","")).strip() or "—"
                            _oviss  = _ov_mh_issues.get(str(_ovr.get("Name","")), [])
                            _ovpop = _mh_popup_html(
                                _ovr.get("Name", "—"), _ovhj, _ovst, _ovz, _ovfv, _ovli, _ovhs, _oviss
                            )
                            _ovm_bg = {"Normal":"#27ae60","Monitor":"#ff8c00","Abnormal":"#dc3545"}.get(_ovst,"#27ae60")
                            _ovis_found = (_ov_found is not None and str(_ovr.get("Name","")).lower()==str(_ov_found.get("Name","")).lower())
                            _ovmhtml = (f'<div style="position:relative;width:60px;height:60px;display:flex;align-items:center;justify-content:center;">'
                                        f'<div class="mh-found-ring" style="pointer-events:none;"></div><div class="mh-found-ring mh-found-ring-delay" style="pointer-events:none;"></div>'
                                        f'<div style="position:relative;z-index:1;width:26px;height:26px;border-radius:50%;background:{_ovm_bg};border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.4);display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:13px;color:white;font-family:sans-serif;">{"★" if _ovhj else "M"}</div></div>'
                                        ) if _ovis_found else (
                                        f'<div style="display:flex;flex-direction:column;align-items:center;transform-origin:top center;">'
                                        f'<div style="width:26px;height:26px;border-radius:50%;background:{_ovm_bg};border:2px solid white;box-shadow:0 1px 4px rgba(0,0,0,.4);display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:13px;color:white;font-family:sans-serif;">{"★" if _ovhj else "M"}</div></div>')
                            folium.Marker(
                                location=[_ovlat,_ovlon],
                                popup=folium.Popup(_ovpop, max_width=260),
                                tooltip=f"{_ovr.get('Name','—')} | {'JOINT | ' if _ovhj else ''}{_ovst}",
                                z_index_offset=3000 if _ovis_found else {"Abnormal":2000,"Monitor":1000,"Normal":0}.get(_ovst,0),
                                icon=folium.DivIcon(html=_ovmhtml, icon_size=(60,60) if _ovis_found else (40,44), icon_anchor=(30,30) if _ovis_found else (20,13)),
                            ).add_to(_ov_marker_layer)

                        if _ovf_coords:
                            _ov_st_lc = {"Normal": "#27ae60", "Monitor": "#e67e22", "Abnormal": "#dc3545"}
                            _ovf_st = {}
                            for _ovfn2 in _ovf_coords:
                                _ovfn2_df = _ovz_lines[_ovz_lines["Feeder"]==_ovfn2] if "Feeder" in _ovz_lines.columns else pd.DataFrame()
                                _ovfn2_sts = _ovfn2_df["Status"].tolist() if "Status" in _ovfn2_df.columns else ["Normal"]
                                _ovf_st[_ovfn2] = ("Abnormal" if "Abnormal" in _ovfn2_sts else "Monitor" if "Monitor" in _ovfn2_sts else "Normal")
                            for _ovfn, _ovfc in _ovf_coords.items():
                                _ovph  = _ovf_phase.get(_ovfn, "")
                                _ovlc  = _ov_st_lc.get(_ovf_st.get(_ovfn, "Normal"), "#27ae60")
                                _off_m = _ov_ph_offsets.get(_ovph, 0.0)
                                _ovfc_off = _ov_offset_coords(_ovfc, _off_m)
                                if len(_ovfc_off) > 1:
                                    folium.PolyLine(
                                        locations=_ovfc_off, color=_ovlc, weight=2.5, opacity=0.9,
                                        tooltip=f"{_ovfn} | Phase {_ovph or '—'} | {_ovz}",
                                    ).add_to(_ov_m)
                                    _ovmi = len(_ovfc_off) // 2
                                    _ovml = ([(_ovfc_off[_ovmi-1][0]+_ovfc_off[_ovmi][0])/2,
                                              (_ovfc_off[_ovmi-1][1]+_ovfc_off[_ovmi][1])/2]
                                             if _ovmi > 0 else _ovfc_off[0])
                                    _ph_lbl = f"Ph.{_ovph}" if _ovph else _ovfn
                                    folium.Marker(location=_ovml, z_index_offset=4000,
                                        icon=folium.DivIcon(
                                            html=f'<div style="display:inline-block;font-size:9px;font-weight:bold;color:{_ovlc};background:rgba(255,255,255,.9);padding:1px 5px;border-radius:3px;white-space:nowrap;border:1px solid {_ovlc};font-family:sans-serif;transform:translateX(-50%) rotate(90deg);transform-origin:center center;">{_ph_lbl}</div>',
                                            icon_size=(1,20), icon_anchor=(0,10))).add_to(_ov_m)

                        if _ovz_coords and _map_show_zone_labels:
                            _ovc_lat = sum(c[0] for c in _ovz_coords)/len(_ovz_coords)
                            _ovc_lon = sum(c[1] for c in _ovz_coords)/len(_ovz_coords)
                            _ovzc2 = _ov_zline_colors.get(_ovz,"#607d8b")
                            folium.Marker(location=[_ovc_lat,_ovc_lon], z_index_offset=5000,
                                icon=folium.DivIcon(html=f'<div style="font-size:12px;font-weight:bold;color:white;background:{_ovzc2};padding:3px 10px;border-radius:4px;white-space:nowrap;box-shadow:0 1px 4px rgba(0,0,0,.5);">{_ovz}</div>',
                                                    icon_size=(70,24), icon_anchor=(35,12))).add_to(_ov_m)

                    if _ov_found is None and not _ov_valid.empty:
                        _ov_m.fit_bounds(
                            [[_ov_valid["Latitude"].min(), _ov_valid["Longitude"].min()],
                             [_ov_valid["Latitude"].max(), _ov_valid["Longitude"].max()]],
                            padding=[20, 20]
                        )
                    if _ov_found is not None:
                        st.markdown(f'<div style="font-size:11px;padding:3px 8px;background:#d4edda;border:1px solid #c3e6cb;border-radius:4px;color:#155724;margin-bottom:4px;">📍 <b>{_ov_found.get("Name","")}</b> — {_ov_found.get("Zone","")}</div>', unsafe_allow_html=True)
                    st_folium(_ov_m, use_container_width=True, height=210, returned_objects=[])

                # ── Buttons below map ─────────────────────────────────
                _mb_gap, _mb_set, _mb_edt = st.columns([6, 1, 1])
                with _mb_set:
                    if st.button("⚙️", key="btn_map_settings", help="Settings", use_container_width=True):
                        st.session_state.pop("_dlg_prefs_loaded", None)
                        _map_settings_dialog()
                with _mb_edt:
                    if st.button("✏️", key="btn_ov_edit", help="Edit Data", use_container_width=True):
                        _ov_edit_dialog()

        # FOOTER
        st.markdown(
            f'<div style="{_S}display:flex;justify-content:space-between;align-items:center;'
            f'background:#f0f4f8;border-radius:4px;padding:4px 12px;margin-top:3px;'
            f'border-top:2px solid #2c3e50;">'
            f'<span style="font-size:9px;color:#555;">Prepared by: _______________</span>'
            f'<span style="font-size:9px;color:#555;">Approved by: _______________</span>'
            f'<span style="font-size:9px;color:#555;">Rev: 0 &nbsp;|&nbsp; {_today_str}</span>'
            f'</div>',
            unsafe_allow_html=True
        )

        # ── Zone Breakdown — TABLE OF CABLES ─────────────────────────
        if not _ov_df.empty and "Zone" in _ov_df.columns:
            _zb_st_bg = {"Abnormal": "#dc3545", "Monitor": "#e67e22", "Normal": "#27ae60"}
            _zb_zh_bg = {"Abnormal": "#c0392b", "Monitor": "#d35400", "Normal": "#1e8449"}
            _zb_zh_lbl= {"Abnormal": "⚠ ABNORMAL", "Monitor": "⚡ MONITOR", "Normal": "✓ NORMAL"}
            _zb_row_bg= {"Abnormal": "#fff5f5", "Monitor": "#fffbf0", "Normal": "white"}
            _TH2 = "padding:3px 6px;border:1px solid #dde3ea;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:0.3px;white-space:nowrap;"
            _TD2 = "padding:3px 6px;border:1px solid #dde3ea;font-size:10px;"

            _zb_parts = ['<div style="font-family:sans-serif;">']
            for _zn in sorted(_ov_df["Zone"].dropna().unique()):
                _zn_df = _ov_df[_ov_df["Zone"] == _zn].sort_values("Name").reset_index(drop=True)
                if _zn_df.empty:
                    continue
                _zn_sts = _zn_df["Status"].tolist() if "Status" in _zn_df.columns else ["Normal"]
                _zn_worst = "Abnormal" if "Abnormal" in _zn_sts else ("Monitor" if "Monitor" in _zn_sts else "Normal")
                _zn_hbg = _zb_zh_bg.get(_zn_worst, "#1e8449")
                _zn_lbl = _zb_zh_lbl.get(_zn_worst, "✓ NORMAL")
                _zb_parts.append(
                    f'<div style="margin-bottom:10px;">'
                    f'<div style="background:{_zn_hbg};color:white;padding:5px 10px;font-size:10px;font-weight:700;'
                    f'letter-spacing:0.6px;border-radius:4px 4px 0 0;display:flex;justify-content:space-between;">'
                    f'<span>{_zn.upper()}</span><span>{_zn_lbl}</span></div>'
                    f'<table style="width:100%;border-collapse:collapse;">'
                    f'<thead><tr style="background:#f0f4f8;">'
                    f'<th style="{_TH2}text-align:center;width:32px;">No.</th>'
                    f'<th style="{_TH2}">Line No. (Manhole)</th>'
                    f'<th style="{_TH2}">Feeder</th>'
                    f'<th style="{_TH2}text-align:center;">IR Status</th>'
                    f'<th style="{_TH2}text-align:center;">PD Status</th>'
                    f'<th style="{_TH2}text-align:center;">Health Score</th>'
                    f'<th style="{_TH2}text-align:center;">Last Inspected</th>'
                    f'<th style="{_TH2}text-align:center;">Remark</th>'
                    f'</tr></thead><tbody>'
                )
                for _zi, _mhr in _zn_df.iterrows():
                    _mn   = str(_mhr.get("Name", "—"))
                    _mfdr = str(_mhr.get("Feeder", "")) or "—"
                    _mhs_v= _mhr.get("Health Score", 0.0)
                    _mhs  = float(_mhs_v) if _mhs_v not in ("", None) and not pd.isna(_mhs_v) else 0.0
                    _mli  = str(_mhr.get("Last Inspected", "")) or "—"
                    _mst  = str(_mhr.get("Status", "Normal"))
                    _mhj  = int(_mhr.get("Has Joint", 0)) if _mhr.get("Has Joint") not in ("", None) else 0
                    _mi   = _insp_data.get(_mn, {})
                    _mir  = str(_mi.get("ir_status", "")) or "—"
                    _mpd  = str(_mi.get("pd_status", "")) or "—"
                    _rbg  = _zb_row_bg.get(_mst, "white")
                    _hsc  = "#dc3545" if _mhs < 60 else ("#e67e22" if _mhs < 80 else "#27ae60")

                    def _zpill(s, _bg_map=_zb_st_bg):
                        c = _bg_map.get(s)
                        if not c:
                            return f'<span style="color:#888;">{s}</span>'
                        return f'<span style="background:{c};color:white;padding:1px 7px;border-radius:3px;font-size:9px;font-weight:600;">{s}</span>'

                    _rem = "JOINT" if _mhj else ""
                    _zb_parts.append(
                        f'<tr style="background:{_rbg};">'
                        f'<td style="{_TD2}text-align:center;color:#999;">{_zi+1}</td>'
                        f'<td style="{_TD2}font-weight:600;">{_mn}</td>'
                        f'<td style="{_TD2}color:#555;">{_mfdr}</td>'
                        f'<td style="{_TD2}text-align:center;">{_zpill(_mir)}</td>'
                        f'<td style="{_TD2}text-align:center;">{_zpill(_mpd)}</td>'
                        f'<td style="{_TD2}text-align:center;font-weight:700;color:{_hsc};">{_mhs:.0f}%</td>'
                        f'<td style="{_TD2}text-align:center;color:#555;">{_mli}</td>'
                        f'<td style="{_TD2}text-align:center;color:#7b5ea7;font-weight:600;">{_rem}</td>'
                        f'</tr>'
                    )
                _zb_parts.append('</tbody></table></div>')
            _zb_parts.append('</div>')

            _zb_html = "".join(_zb_parts)
        else:
            _zb_html = ""

        # ── Equalise Test Trend box height to GPS Map box height ────
        st.markdown("""<style>
[data-testid="stHorizontalBlock"]:has(iframe[title="streamlit_folium.st_folium"]){align-items:stretch!important}
[data-testid="stHorizontalBlock"]:has(iframe[title="streamlit_folium.st_folium"])>[data-testid="stColumn"]{display:flex!important;flex-direction:column!important}
[data-testid="stHorizontalBlock"]:has(iframe[title="streamlit_folium.st_folium"])>[data-testid="stColumn"]>[data-testid="stVerticalBlock"]{flex:1!important;display:flex!important;flex-direction:column!important}
[data-testid="stHorizontalBlock"]:has(iframe[title="streamlit_folium.st_folium"])>[data-testid="stColumn"]>[data-testid="stVerticalBlock"]>[data-testid="stVerticalBlockBorderWrapper"]{flex:1!important}
</style>""", unsafe_allow_html=True)

        # ── Auto-scale to fit viewport (no scrolling) ──────────────
        _stc.html(("""<script>
(function(){
  var w=window.parent,bc=null,app=null;
  if(w._ugFitPoll){clearInterval(w._ugFitPoll);w._ugFitPoll=null;}
  if(typeof w._ugFitCleanup==='function'){w._ugFitCleanup();}
  function cleanup(){
    if(!bc)bc=w.document.querySelector('.main .block-container');
    if(bc){bc.style.transform='';bc.style.width='';bc.style.maxWidth='';}
    if(!app)app=w.document.querySelector('[data-testid="stMain"]')||w.document.querySelector('.main');
    if(app)app.style.overflow='';
    var _mo=w.document.getElementById('ug-zone-modal');
    if(_mo)_mo.remove();
    var _sego=w.document.getElementById('ug-seg-modal');
    if(_sego)_sego.remove();
  }
  w._ugFitCleanup=cleanup;
  function wireNav(){
    var p=w.document,a=p.getElementById('ug-add-btn'),e=p.getElementById('ug-edit-btn');
    if(!a||!e){setTimeout(wireNav,200);return;}
    function nav(){
      var labels=Array.from(p.querySelectorAll('[data-testid="stRadio"] label'));
      var t=labels.find(function(l){return l.innerText.trim()==='Inspection Sheet';});
      if(t){var i=t.querySelector('input');(i||t).click();}
    }
    a.onclick=nav;
    e.onclick=function(){
      var labels=Array.from(p.querySelectorAll('[data-testid="stRadio"] label'));
      var t=labels.find(function(l){return l.innerText.trim()==='Edit Data';});
      if(t){var i=t.querySelector('input');(i||t).click();}
    };
    var ch=p.getElementById('ug-ch-hdr');
    if(ch){
      if(!p.getElementById('ug-zone-modal')){
        var mo=p.createElement('div');
        mo.id='ug-zone-modal';
        mo.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:none;align-items:center;justify-content:center;';
        var inn=p.createElement('div');
        inn.style.cssText='background:white;border-radius:8px;max-width:92vw;max-height:88vh;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 8px 32px rgba(0,0,0,.35);min-width:640px;';
        var mhd=p.createElement('div');
        mhd.style.cssText='background:#00b8eb;color:white;padding:8px 16px;font-size:12px;font-weight:700;letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0;';
        mhd.innerHTML='<span>ZONE BREAKDOWN — TABLE OF CABLES</span><button id="ug-zb-close" style="background:none;border:none;color:white;font-size:22px;cursor:pointer;line-height:1;padding:0 4px;">×</button>';
        var mbd=p.createElement('div');
        mbd.style.cssText='overflow:auto;padding:12px;font-family:sans-serif;';
        mbd.innerHTML="ZONE_HTML_PLACEHOLDER";
        inn.appendChild(mhd);inn.appendChild(mbd);mo.appendChild(inn);
        mo.addEventListener('click',function(ev){if(ev.target===mo)mo.style.display='none';});
        p.body.appendChild(mo);
        p.getElementById('ug-zb-close').addEventListener('click',function(){mo.style.display='none';});
      }
      ch.onclick=function(){p.getElementById('ug-zone-modal').style.display='flex';};
    }
    var ap=p.getElementById('ug-ap-hdr');
    if(ap){
      if(!p.getElementById('ug-ap-modal')){
        var apm=p.createElement('div');
        apm.id='ug-ap-modal';
        apm.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:none;align-items:center;justify-content:center;';
        var apinn=p.createElement('div');
        apinn.style.cssText='background:white;border-radius:8px;max-width:780px;width:90vw;max-height:85vh;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 8px 32px rgba(0,0,0,.35);';
        var aphd=p.createElement('div');
        aphd.style.cssText='background:#00b8eb;color:white;padding:10px 16px;font-size:13px;font-weight:700;letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0;';
        aphd.innerHTML='<span>RECOMMENDED ACTION PLAN — FULL DETAIL</span><button id="ug-ap-close" style="background:none;border:none;color:white;font-size:22px;cursor:pointer;line-height:1;padding:0 4px;">×</button>';
        var apbd=p.createElement('div');
        apbd.style.cssText='overflow:auto;padding:12px;font-family:sans-serif;';
        apbd.innerHTML="AP_HTML_PLACEHOLDER";
        apinn.appendChild(aphd);apinn.appendChild(apbd);apm.appendChild(apinn);
        apm.addEventListener('click',function(ev){if(ev.target===apm)apm.style.display='none';});
        p.body.appendChild(apm);
        p.getElementById('ug-ap-close').addEventListener('click',function(){apm.style.display='none';});
      }
      ap.onclick=function(){p.getElementById('ug-ap-modal').style.display='flex';};
    }
    var df=p.getElementById('ug-def-hdr');
    if(df){
      if(!p.getElementById('ug-def-modal')){
        var dfm=p.createElement('div');
        dfm.id='ug-def-modal';
        dfm.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:none;align-items:center;justify-content:center;';
        var dfinn=p.createElement('div');
        dfinn.style.cssText='background:white;border-radius:8px;max-width:1000px;width:94vw;max-height:88vh;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 8px 32px rgba(0,0,0,.35);';
        var dfhd=p.createElement('div');
        dfhd.style.cssText='background:#00b8eb;color:white;padding:10px 16px;font-size:13px;font-weight:700;letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0;';
        dfhd.innerHTML='<span>DEFECT &amp; ISSUE SUMMARY — FULL DETAIL</span><button id="ug-def-close" style="background:none;border:none;color:white;font-size:22px;cursor:pointer;line-height:1;padding:0 4px;">×</button>';
        var dfbd=p.createElement('div');
        dfbd.style.cssText='overflow:auto;padding:14px;font-family:sans-serif;flex:1;min-height:0;';
        dfbd.innerHTML="DEFECT_HTML_PLACEHOLDER";
        dfinn.appendChild(dfhd);dfinn.appendChild(dfbd);dfm.appendChild(dfinn);
        dfm.addEventListener('click',function(ev){if(ev.target===dfm)dfm.style.display='none';});
        p.body.appendChild(dfm);
        p.getElementById('ug-def-close').addEventListener('click',function(){dfm.style.display='none';});
      }
      df.onclick=function(){p.getElementById('ug-def-modal').style.display='flex';};
    }
    // (Manhole GPS Mapping header is now a native Streamlit button — no JS nav needed.)
    var cr=p.getElementById('ug-crit-hdr');
    if(cr){
      if(!p.getElementById('ug-crit-modal')){
        var crm=p.createElement('div');
        crm.id='ug-crit-modal';
        crm.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:none;align-items:center;justify-content:center;';
        var crinn=p.createElement('div');
        crinn.style.cssText='background:white;border-radius:8px;max-width:900px;width:94vw;max-height:88vh;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 8px 32px rgba(0,0,0,.35);';
        var crhd=p.createElement('div');
        crhd.style.cssText='background:#00b8eb;color:white;padding:10px 16px;font-size:13px;font-weight:700;letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0;';
        crhd.innerHTML='<span>CRITICAL &amp; WARNING LOCATIONS — FULL DETAIL</span><button id="ug-crit-close" style="background:none;border:none;color:white;font-size:22px;cursor:pointer;line-height:1;padding:0 4px;">×</button>';
        var crtb=p.createElement('div');
        crtb.style.cssText='display:flex;gap:8px;padding:8px 16px;background:#f5f9fc;border-bottom:1px solid #dde3ea;flex-shrink:0;';
        var crbl=p.createElement('button');
        crbl.id='ug-crit-btn-line';
        crbl.textContent='Line View';
        crbl.style.cssText='background:#00b8eb;color:white;border:1px solid #00b8eb;border-radius:4px;padding:4px 14px;font-size:11px;font-weight:600;cursor:pointer;';
        var crbt=p.createElement('button');
        crbt.id='ug-crit-btn-table';
        crbt.textContent='Table View';
        crbt.style.cssText='background:white;color:#333;border:1px solid #ccc;border-radius:4px;padding:4px 14px;font-size:11px;font-weight:600;cursor:pointer;';
        crbl.addEventListener('click',function(){
          p.getElementById('ug-crit-line-view').style.display='block';
          p.getElementById('ug-crit-table-view').style.display='none';
          crbl.style.background='#00b8eb';crbl.style.color='white';
          crbt.style.background='white';crbt.style.color='#333';
        });
        crbt.addEventListener('click',function(){
          p.getElementById('ug-crit-line-view').style.display='none';
          p.getElementById('ug-crit-table-view').style.display='block';
          crbt.style.background='#00b8eb';crbt.style.color='white';
          crbl.style.background='white';crbl.style.color='#333';
        });
        crtb.appendChild(crbl);crtb.appendChild(crbt);
        var crbd=p.createElement('div');
        crbd.style.cssText='overflow:auto;padding:16px;font-family:sans-serif;flex:1;min-height:0;';
        var crlv=p.createElement('div');
        crlv.id='ug-crit-line-view';
        crlv.innerHTML="CRIT_HTML_PLACEHOLDER";
        var crtv=p.createElement('div');
        crtv.id='ug-crit-table-view';
        crtv.style.display='none';
        crtv.innerHTML="CRIT_TABLE_PLACEHOLDER";
        crbd.appendChild(crlv);crbd.appendChild(crtv);
        crinn.appendChild(crhd);crinn.appendChild(crtb);crinn.appendChild(crbd);crm.appendChild(crinn);
        crm.addEventListener('click',function(ev){if(ev.target===crm)crm.style.display='none';});
        p.body.appendChild(crm);
        p.getElementById('ug-crit-close').addEventListener('click',function(){crm.style.display='none';});
      }
      cr.onclick=function(){p.getElementById('ug-crit-modal').style.display='flex';};
    }
    var seg=p.getElementById('ug-seg-hdr');
    if(seg){
      if(!p.getElementById('ug-seg-modal')){
        var segm=p.createElement('div');
        segm.id='ug-seg-modal';
        segm.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:99999;display:none;align-items:center;justify-content:center;';
        var seginn=p.createElement('div');
        seginn.style.cssText='background:white;border-radius:8px;max-width:1000px;width:94vw;max-height:88vh;overflow:hidden;display:flex;flex-direction:column;box-shadow:0 8px 32px rgba(0,0,0,.35);';
        var seghd=p.createElement('div');
        seghd.style.cssText='background:#00b8eb;color:white;padding:10px 16px;font-size:13px;font-weight:700;letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center;flex-shrink:0;';
        seghd.innerHTML='<span>ROUTE OVERVIEW — FULL SEGMENT VIEW</span><button id="ug-seg-close" style="background:none;border:none;color:white;font-size:22px;cursor:pointer;line-height:1;padding:0 4px;">×</button>';
        var segbd=p.createElement('div');
        segbd.style.cssText='overflow:auto;padding:16px;font-family:sans-serif;flex:1;min-height:0;background:#f0f4f8;';
        segbd.innerHTML="SEG_HTML_PLACEHOLDER";
        seginn.appendChild(seghd);seginn.appendChild(segbd);segm.appendChild(seginn);
        segm.addEventListener('click',function(ev){if(ev.target===segm)segm.style.display='none';});
        p.body.appendChild(segm);
        p.getElementById('ug-seg-close').addEventListener('click',function(){segm.style.display='none';});
      }
      seg.onclick=function(){p.getElementById('ug-seg-modal').style.display='flex';};
    }
  }
  wireNav();
  function fit(){
    bc=w.document.querySelector('.main .block-container');
    if(!bc)return;
    cleanup();
    var hdr=w.document.querySelector('[data-testid="stHeader"]');
    var hh=hdr?hdr.offsetHeight:58;
    var avail=w.innerHeight-hh-2;
    var sc=bc.scrollHeight;
    if(sc>avail){
      var s=Math.max(0.4,avail/sc);
      bc.style.transform='scale('+s.toFixed(4)+')';
      bc.style.transformOrigin='top left';
      bc.style.width=(100/s).toFixed(1)+'%';
      bc.style.maxWidth=(100/s).toFixed(1)+'%';
      app=w.document.querySelector('[data-testid="stMain"]')||w.document.querySelector('.main');
      if(app)app.style.overflow='hidden';
    }
  }
  setTimeout(fit,150);setTimeout(fit,600);
  w.addEventListener('resize',fit);
  w._ugFitPoll=setInterval(function(){
    var us=false;
    try{var ifs=w.document.querySelectorAll('iframe');for(var i=0;i<ifs.length;i++){try{if(ifs[i].contentWindow===window){us=true;break;}}catch(e){}}}catch(e){}
    if(!us){cleanup();clearInterval(w._ugFitPoll);w._ugFitPoll=null;w._ugFitCleanup=null;}
  },500);
})();
</script>""").replace('"ZONE_HTML_PLACEHOLDER"', json.dumps(_zb_html)).replace('"AP_HTML_PLACEHOLDER"', json.dumps(_act_full_html)).replace('"CRIT_HTML_PLACEHOLDER"', json.dumps(_crit_full_html)).replace('"CRIT_TABLE_PLACEHOLDER"', json.dumps(_crit_table_html)).replace('"DEFECT_HTML_PLACEHOLDER"', json.dumps(_defect_full_html)).replace('"SEG_HTML_PLACEHOLDER"', json.dumps(_seg_full_html)), height=1)

        # ── PDF Export button (below footer) ───────────────────────
        st.markdown('<div class="ug-pdf-btn-row">', unsafe_allow_html=True)
        _stc.html("""
        <button onclick="window.parent.print()" title="A4 portrait · 300 DPI — enable Background graphics in print dialog" style="
            background:#1565c0;color:white;border:none;border-radius:5px;
            padding:5px 14px;font-size:12px;font-weight:600;cursor:pointer;
            font-family:sans-serif;display:flex;align-items:center;gap:6px;
            box-shadow:0 1px 4px rgba(0,0,0,.25);">
            📄 Export PDF (A4)
        </button>""", height=36)
        st.markdown('</div>', unsafe_allow_html=True)

# ==========================================
# Edit Data Page
# ==========================================
if page == "Edit Data":
    _, _back_col = st.columns([5, 1])
    with _back_col:
        if st.button("← Back to Overview", use_container_width=True, key="edit_back"):
            _goto("Overview")
    st.markdown("### Edit Data")

    _ed_db_ok = db.is_connected()
    if not _ed_db_ok:
        st.warning("Database not connected.", icon="⚠️")

    # Filters (apply to both the inspection table and the asset editor)
    _ed_zone_opts = ["All Zones"] + zone_data.get_zone_names()[1:]
    _ed_fz, _ed_fn = st.columns(2)
    with _ed_fz:
        _ed_zone = st.selectbox("Filter by Zone", _ed_zone_opts, key="edit_data_zone")
    with _ed_fn:
        # Suggest manhole names (typeahead) instead of free text. A Streamlit
        # selectbox is searchable — typing filters the list — so the user can
        # "guess"/pick a name. Falls back to a text box when no DB is available.
        _name_opts = []
        if _ed_db_ok:
            try:
                _mdf_n = db.get_manholes_df(_ed_zone if _ed_zone != "All Zones" else None)
                if not _mdf_n.empty and "Name" in _mdf_n.columns:
                    _name_opts = sorted(_mdf_n["Name"].dropna().astype(str).unique().tolist())
            except Exception:
                _name_opts = []
        if _name_opts:
            _ed_name_sel = st.selectbox("Find by name", ["(all manholes)"] + _name_opts,
                                        key="edit_data_name_sel",
                                        help="Type to search, then pick a manhole name")
            _ed_name_q = "" if _ed_name_sel == "(all manholes)" else _ed_name_sel
        else:
            _ed_name_q = st.text_input("Find by name", key="edit_data_name",
                                       placeholder="🔍 type part of a manhole name...")

    if _ed_db_ok:
        _rcl, _ = st.columns([1, 3])
        with _rcl:
            if st.button("🔄 Recalculate health scores", use_container_width=True, key="edit_recalc_hi"):
                _n_rc = db.update_manhole_health_scores()
                st.success(f"Recalculated {_n_rc} manhole health score(s) from the latest inspections.")

    # ── Inspection Records — all data saved from the Inspection Sheet ──
    st.markdown("#### Inspection Records (all data)")
    _insp_df = db.get_inspections_df() if _ed_db_ok else pd.DataFrame()
    if not _insp_df.empty:
        _insp_f = _insp_df
        if _ed_zone and _ed_zone != "All Zones":
            if _ed_zone in zone_data.FEEDERS and "feeder_name" in _insp_f.columns:
                _insp_f = _insp_f[_insp_f["feeder_name"] == _ed_zone]
            elif "zone" in _insp_f.columns:
                _insp_f = _insp_f[_insp_f["zone"] == _ed_zone]
        if _ed_name_q and "manhole_name" in _insp_f.columns:
            _insp_f = _insp_f[_insp_f["manhole_name"].astype(str).str.contains(_ed_name_q, case=False, na=False)]
        _cap_c, _dl_c = st.columns([4, 1])
        with _cap_c:
            st.caption(f"{len(_insp_f)} record(s) · {len(_insp_f.columns)} columns")
        with _dl_c:
            st.download_button("⬇ Export CSV", _insp_f.to_csv(index=False).encode("utf-8-sig"),
                               file_name="inspections.csv", mime="text/csv",
                               use_container_width=True, key="edit_insp_csv")
        # ── Edit/remove: same checkbox-row pattern as the asset editor below —
        #    tick a row's checkbox + the trash icon to delete it, then Save. ──
        st.caption("Change any cell, or tick a row's checkbox and use the 🗑 icon to delete it, then **Save to DB**. "
                   "`id` and `created_at` are read-only; new blank rows aren't saved here — use the Inspection Sheet.")
        _insp_disabled = [c for c in ("id", "created_at") if c in _insp_f.columns]
        _insp_edited = st.data_editor(
            _insp_f,
            disabled=_insp_disabled,
            num_rows="dynamic",
            hide_index=True,
            use_container_width=True,
            key="edit_data_insp_editor",
        )
        if _ed_db_ok:
            _orig_insp_ids = set(_insp_f["id"].dropna().tolist()) if "id" in _insp_f.columns else set()
            _new_insp_ids = set(_insp_edited["id"].dropna().tolist()) if "id" in _insp_edited.columns else set()
            _deleted_insp_ids = _orig_insp_ids - _new_insp_ids
            if _deleted_insp_ids:
                st.warning(f"⚠️ {len(_deleted_insp_ids)} record(s) marked for deletion. "
                           "Tick **Confirm deletions** below, then Save.")
            _confirm_insp_del = st.checkbox("Confirm deletions (permanent)", key="edit_insp_confirm_del")
            if st.button("💾 Save to DB", use_container_width=True, type="primary", key="edit_data_insp_save"):
                if _deleted_insp_ids and not _confirm_insp_del:
                    st.error(f"⚠️ {len(_deleted_insp_ids)} record(s) will be permanently deleted. "
                             "Tick **Confirm deletions** above, then Save again.")
                else:
                    for _did in _deleted_insp_ids:
                        db.delete_inspection(int(_did))
                    _updated = 0
                    for _, _irow in _insp_edited.iterrows():
                        _rid = _irow.get("id")
                        if _rid is None or (isinstance(_rid, float) and pd.isna(_rid)):
                            continue
                        if db.update_inspection_raw(_irow.to_dict()):
                            _updated += 1
                    # Edits change measurements → refresh stored health scores so the
                    # Overview gauge / risk matrix / predictions stay in sync.
                    _rec = db.update_manhole_health_scores()
                    st.success(f"Saved. {_updated} updated, {len(_deleted_insp_ids)} deleted · "
                               f"recalculated {_rec} manhole health score(s).")
                    st.session_state.pop("edit_data_insp_editor", None)
                    st.rerun()
        else:
            st.info("Connect a database to save changes permanently.")
    else:
        st.info("No inspection records yet." if _ed_db_ok else "Connect a database to view inspection records.")

    # ── Manhole asset editor ──
    with st.expander("Edit Manhole Assets (coordinates, status, criticality)"):
        _ed_df = db.get_manholes_full_df() if _ed_db_ok else zone_data.get_default_manholes_df()
        if _ed_zone and _ed_zone != "All Zones" and not _ed_df.empty:
            if _ed_zone in zone_data.FEEDERS and "Feeder" in _ed_df.columns:
                _ed_df = _ed_df[_ed_df["Feeder"] == _ed_zone].reset_index(drop=True)
            elif "Zone" in _ed_df.columns:
                _ed_df = _ed_df[_ed_df["Zone"] == _ed_zone].reset_index(drop=True)
        if _ed_name_q and "Name" in _ed_df.columns:
            _ed_df = _ed_df[_ed_df["Name"].astype(str).str.contains(_ed_name_q, case=False, na=False)].reset_index(drop=True)
        st.caption(f"Showing {len(_ed_df)} asset(s).")

        _ed_edited = st.data_editor(
            _ed_df,
            column_config={
                "Name": st.column_config.TextColumn("Asset Name", required=True),
                "Zone": st.column_config.SelectboxColumn("Zone", options=zone_data.get_zone_names()[1:]),
                "Feeder": st.column_config.TextColumn("Feeder"),
                "Latitude": st.column_config.NumberColumn("Latitude (N)", format="%.6f", required=True),
                "Longitude": st.column_config.NumberColumn("Longitude (E)", format="%.6f", required=True),
                "Status": st.column_config.SelectboxColumn("Status", options=["Normal", "Monitor", "Abnormal"]),
                "Last Inspected": st.column_config.TextColumn("Last Inspected"),
                "Health Score": st.column_config.NumberColumn("Health Score (%)", format="%.1f%%"),
                "Phase": st.column_config.TextColumn("Phase"),
                "Has Joint": st.column_config.CheckboxColumn("Has Joint"),
                "Voltage Class": st.column_config.SelectboxColumn("Voltage Class", options=["MV", "HV"]),
                "Redundancy": st.column_config.SelectboxColumn("Redundancy", options=["meshed", "n-1", "partial", "radial", "none"]),
                "Load Factor": st.column_config.NumberColumn("Load Factor", min_value=0.0, max_value=1.0, step=0.05, format="%.2f"),
            },
            num_rows="dynamic",
            hide_index=True,
            use_container_width=True,
            key="edit_data_editor",
        )
        if _ed_db_ok:
            _confirm_asset_del = st.checkbox("Confirm deletions (also deletes that manhole's inspections)",
                                             key="edit_asset_confirm_del")
            if st.button("Save to DB", use_container_width=True, type="primary", key="edit_data_save"):
                _orig = set(_ed_df["Name"].dropna().tolist()) if "Name" in _ed_df.columns else set()
                _new = set(_ed_edited["Name"].dropna().tolist()) if "Name" in _ed_edited.columns else set()
                _deleted = _orig - _new
                if _deleted and not _confirm_asset_del:
                    st.error(f"⚠️ {len(_deleted)} manhole(s) will be deleted **with all their inspections**: "
                             f"{', '.join(sorted(_deleted))}. Tick **Confirm deletions** above, then Save again.")
                else:
                    for _nm in _deleted:
                        db.delete_manhole(_nm)
                    for _, _row in _ed_edited.iterrows():
                        if _row.get("Name"):
                            db.upsert_manhole(_row.to_dict())
                    st.success(f"Saved. {len(_deleted)} deleted, {len(_ed_edited)} updated.")
                    st.session_state.pop("edit_data_editor", None)
                    st.rerun()
        else:
            st.info("Connect a database to save changes permanently.")

# ==========================================
# Page 1: Inspection Sheet
# ==========================================
def _render_visual_sheet(db_ok):
    """GPSC manhole physical/visual inspection sheet (the paper form)."""
    st.markdown("#### 📋 Underground Cable Inspection Sheet — Manhole Visual (GPSC)")
    if not db_ok:
        st.caption("⚠️ Database disconnected — you can fill the form, but saving needs a DB.")

    _COND = ["Normal", "Poor", "Bad"]

    def _parse(js, default):
        try:
            _v = json.loads(js) if js else None
            return _v if _v else default
        except Exception:
            return default

    # ── Header ────────────────────────────────────────────────────────
    _mh_opts = []
    if db_ok:
        try:
            _mdf = db.get_manholes_df()
            if not _mdf.empty and "Name" in _mdf.columns:
                _mh_opts = sorted(_mdf["Name"].dropna().astype(str).unique().tolist())
        except Exception:
            _mh_opts = []
    _h1, _h2, _h3 = st.columns(3)
    with _h1:
        if _mh_opts:
            _sel = st.selectbox("Manhole Name", ["—"] + _mh_opts, key="vs_mh")
            _mh_name = "" if _sel == "—" else _sel
        else:
            _mh_name = st.text_input("Manhole Name", key="vs_mh_txt")
    with _h2:
        _vs_date = st.date_input("Inspect date", value=datetime.now().date(), key="vs_date")
    with _h3:
        _mh_type = st.text_input("Manhole type", key="vs_type")
    _h4, _h5, _h6 = st.columns(3)
    with _h4:
        _location = st.text_input("Manhole Location", key="vs_loc")
    with _h5:
        _feeder_no = st.text_input("No. of cable feeder", key="vs_feeder")
    with _h6:
        _gps = st.text_input("GPS mark", key="vs_gps")

    _loaded = db.load_manhole_visual(_mh_name) if (db_ok and _mh_name) else {}

    # ── Manhole room ──────────────────────────────────────────────────
    st.markdown("##### Manhole room — Visual inspection")
    _room_default = [{"Item": n, "Condition": "Normal", "Remark": ""} for n in
                     ["Manhole gate/cover condition", "Manhole wall", "Manhole floor",
                      "Manhole cleaning", "Other"]]
    _room_df = st.data_editor(
        pd.DataFrame(_parse(_loaded.get("room_json"), _room_default)),
        column_config={"Condition": st.column_config.SelectboxColumn(options=_COND, width="small")},
        hide_index=True, use_container_width=True, key="vs_room", disabled=["Item"])

    # ── Cable structure supporting ────────────────────────────────────
    st.markdown("##### Cable structure supporting — Visual inspection")
    _struct_default = [{"Item": n, "Used": False, "Total": 0, "Normal": 0, "Poor": 0, "Bad": 0, "Remark": ""}
                       for n in ["Steel structure poles", "Hanger supporting steel structure",
                                 "Racking pole", "Hanger supporting racking pole",
                                 "Cable racks", "Cable ladder", "Other"]]
    _numc = {c: st.column_config.NumberColumn(min_value=0, width="small") for c in ("Total", "Normal", "Poor", "Bad")}
    _struct_df = st.data_editor(
        pd.DataFrame(_parse(_loaded.get("structure_json"), _struct_default)),
        column_config={"Used": st.column_config.CheckboxColumn(width="small"), **_numc},
        hide_index=True, use_container_width=True, key="vs_struct", disabled=["Item"])
    _struct_note = st.text_input("Note", value=_loaded.get("structure_note") or "", key="vs_struct_note")
    st.caption("**Normal** = no correction needed · **Poor** = monitor next inspection & plan correction "
               "within 1–2 years · **Bad** = plan correction as soon as possible.")

    # ── Cable duct inspection ─────────────────────────────────────────
    st.markdown("##### Cable duct inspection")
    _duct_cols = {c: st.column_config.NumberColumn(min_value=0, width="small") for c in ("Total", "Used", "Spare")}
    _power_default = [{"Side": f"{s} side", "Total": 0, "Used": 0, "Spare": 0} for s in ("1st", "2nd", "3rd")]
    _ctrl_default = [{"Side": f"{s} side", "Total": 0, "Used": 0, "Spare": 0} for s in ("1st", "2nd", "3rd")]
    _d1, _d2 = st.columns(2)
    with _d1:
        st.caption("Power Cable Duct side")
        _power_df = st.data_editor(
            pd.DataFrame(_parse(_loaded.get("power_duct_json"), _power_default)),
            column_config=_duct_cols, hide_index=True, use_container_width=True,
            key="vs_power", disabled=["Side"])
    with _d2:
        st.caption("Control Cable Duct side")
        _ctrl_df = st.data_editor(
            pd.DataFrame(_parse(_loaded.get("control_duct_json"), _ctrl_default)),
            column_config=_duct_cols, hide_index=True, use_container_width=True,
            key="vs_ctrl", disabled=["Side"])
    _duct_remark = st.text_input("Duct remark — if the drawing is wrong/not updated, inform the Engineering Dept.",
                                 value=_loaded.get("duct_remark") or "", key="vs_duct_rmk")

    # ── Manhole grounding system ──────────────────────────────────────
    st.markdown("##### Manhole grounding system")
    _g1, _g2, _g3 = st.columns(3)
    with _g1:
        _gvis = st.selectbox("Visual inspection", _COND,
                             index=_COND.index(_loaded["grounding_visual"]) if _loaded.get("grounding_visual") in _COND else 0,
                             key="vs_gvis")
    with _g2:
        _rod1 = st.text_input("Ground Rod no.1 to Earth (Ω)", value=_loaded.get("ground_rod1") or "", key="vs_rod1")
    with _g3:
        _rod2 = st.text_input("Ground Rod no.2 to Earth (Ω)", value=_loaded.get("ground_rod2") or "", key="vs_rod2")
    st.caption("Based on **NEC 250** Grounding & Bonding — should not exceed **25 Ω**.")
    _gremark = st.text_input("Grounding remark", value=_loaded.get("grounding_remark") or "", key="vs_grmk")

    # ── Responsibility ────────────────────────────────────────────────
    st.markdown("##### Responsibility")
    _resp_default = [{"Role": r, "Company": "", "Name": "", "Date": ""} for r in ("Inspected", "Witnessed", "Reviewed")]
    _resp_df = st.data_editor(
        pd.DataFrame(_parse(_loaded.get("resp_json"), _resp_default)),
        hide_index=True, use_container_width=True, key="vs_resp", disabled=["Role"])

    # ── Save ──────────────────────────────────────────────────────────
    if st.button("💾 Save Visual Sheet", type="primary", key="vs_save"):
        if not _mh_name:
            st.error("Enter or select a Manhole Name first.")
        elif not db_ok:
            st.error("Database disconnected — cannot save.")
        else:
            _rec = {
                "manhole_name": _mh_name, "inspect_date": str(_vs_date),
                "location": _location, "manhole_type": _mh_type,
                "cable_feeder_no": _feeder_no, "gps_mark": _gps,
                "room_json": _room_df.to_json(orient="records"),
                "structure_json": _struct_df.to_json(orient="records"),
                "structure_note": _struct_note,
                "power_duct_json": _power_df.to_json(orient="records"),
                "control_duct_json": _ctrl_df.to_json(orient="records"),
                "duct_remark": _duct_remark,
                "grounding_visual": _gvis, "ground_rod1": _rod1, "ground_rod2": _rod2,
                "grounding_remark": _gremark,
                "resp_json": _resp_df.to_json(orient="records"),
            }
            if db.save_manhole_visual(_rec):
                st.success(f"Saved visual sheet for {_mh_name} ({_vs_date}).")
            else:
                st.error("Save failed.")


if page == "Inspection Sheet":
    st.markdown("""
    <style>
    div[data-testid="stVerticalBlock"]>div{gap:0.1rem!important;}
    div[data-testid="column"]{padding:0 3px!important;}
    /* Compact bordered containers */
    div[data-testid="stVerticalBlockBorderWrapper"]>div{padding:0.35rem 0.5rem!important;}
    /* Compact radio buttons */
    div[data-testid="stRadio"]>div{gap:0.3rem!important;}
    div[data-testid="stRadio"] label{font-size:12px!important;}
    /* Compact inputs */
    div[data-testid="stTextInput"] input,
    div[data-testid="stNumberInput"] input{padding:2px 8px!important;font-size:12px!important;}
    div[data-testid="stSelectbox"] div[data-baseweb="select"]{min-height:30px!important;}
    
    /* ----------------------------------------------------------------- */
    /* ALIGN BOTTOMS OF ALL 3 COLUMNS */
    /* 1. Stretch columns to the same height */
    div[data-testid="stHorizontalBlock"] {
        align-items: stretch !important;
    }
    /* 2. Turn the inside of the column into a vertical flexbox */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] {
        display: flex !important;
        flex-direction: column !important;
        height: 100% !important;
    }
    /* 3. Force the LAST box in each column to stretch down to the bottom */
    div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stVerticalBlockBorderWrapper"]:last-child {
        flex-grow: 1 !important;
        display: flex !important;
        flex-direction: column !important;
    }
    /* ----------------------------------------------------------------- */
    </style>""", unsafe_allow_html=True)

    db_ok = db.is_connected()

    # ── Sub-tab selector: electrical measurements vs the visual paper sheet ──
    _insp_view = st.radio("Inspection type",
                          ["⚡ Electrical Inspection", "📋 Manhole Visual Sheet"],
                          horizontal=True, label_visibility="collapsed", key="insp_view")
    if _insp_view == "📋 Manhole Visual Sheet":
        _vb1, _vb2 = st.columns([5, 1])
        with _vb2:
            if st.button("← Back", use_container_width=True, key="vs_back"):
                _goto("Overview")
        _render_visual_sheet(db_ok)
        st.stop()

    # ── Top bar: title + DB status + back button ──────────────────────
    _tb1, _tb_load, _tb_up, _tb_save, _tb3 = st.columns([2.4, 1, 1, 1, 1])
    with _tb1:
        st.markdown("**Inspection Sheet — GPSC**")
        if not db_ok:
            st.caption("⚠️ MySQL disconnected")
    with _tb3:
        if st.button("← Back", use_container_width=True, key="insp_back"):
            _goto("Overview")
    with _tb_save:
        _save_clicked = st.button("💾 Save", type="primary", use_container_width=True)
    with _tb_load:
        with st.popover("📂 Load", use_container_width=True):
            records = db.list_inspections() if db_ok else []
            if records:
                options = {label: rid for rid, label in records}
                selected_label = st.selectbox("Record:", list(options.keys()), key="load_record_select")
                _lc1, _lc2 = st.columns(2)
                with _lc1:
                    if st.button("Load", use_container_width=True):
                        st.session_state["loaded_record"] = db.load_inspection(options[selected_label])
                        st.rerun()
                with _lc2:
                    if st.button("Delete", use_container_width=True, type="secondary"):
                        if db.delete_inspection(options[selected_label]):
                            st.session_state.pop("loaded_record", None)
                            st.rerun()
            else:
                st.info("No saved records." if db_ok else "Connect MySQL to load records.")

    with _tb_up:
        with st.popover("📤 Upload", use_container_width=True):
            uploaded_file = st.file_uploader("Choose file", type=["xlsx"], key="xlsx_uploader",
                                             label_visibility="collapsed")
            if uploaded_file:
                try:
                    df_upload = pd.read_excel(uploaded_file, engine="openpyxl")
                    st.caption(f"{len(df_upload)} rows detected")
                    col_map = {
                        "Zone": "zone", "Manhole Name": "manhole_name",
                        "Feeder": "feeder_name", "Phase": "phase",
                        "Manhole Location": "manhole_location", "Cable Code": "cable_code",
                        "Cable Type": "cable_type", "Cable Manufacturer": "cable_mfg",
                        "Cross Section (mm2)": "cross_section", "Mfg Year": "mfg_year",
                        "Inspect Date": "inspect_date", "Ambient Temp (C)": "ambient_temp",
                        "Humidity (%)": "humidity", "Joint Type": "joint_type",
                        "Link Box A": "link_box_a", "Link Box B": "link_box_b", "Link Box C": "link_box_c",
                        "Visual Jacket A": "visual_jacket_a",
                        "Visual Jacket B": "visual_jacket_b",
                        "Visual Jacket C": "visual_jacket_c",
                        "Visual Joint A": "visual_joint_a", "Visual Joint B": "visual_joint_b", "Visual Joint C": "visual_joint_c",
                        "Visual Shield A": "visual_shield_a", "Visual Shield B": "visual_shield_b", "Visual Shield C": "visual_shield_c",
                        "IR Status A": "ir_status_a", "IR Status B": "ir_status_b", "IR Status C": "ir_status_c",
                        "PD Status A": "pd_status_a", "PD Status B": "pd_status_b", "PD Status C": "pd_status_c",
                        "Current A": "current_a", "Current B": "current_b", "Current C": "current_c",
                        "Latitude": "latitude", "Longitude": "longitude",
                        "Has Joint": "has_joint",
                        "Voltage Class": "voltage_class",
                        "Redundancy": "redundancy",
                        "Load Factor": "load_factor",
                        "Joint Manufacturer": "joint_mfg",
                        "Joint Install Year": "joint_install_year",
                        "IR Value (MOhm)": "ir_value", "IR Value (MΩ)": "ir_value",
                        "PD Value (pC)": "pd_value",
                        "Tan Delta (%)": "tan_delta",
                        # IR Thermography table columns
                        "IR Jt A (°C)": "_ir_jt_a", "IR Jt B (°C)": "_ir_jt_b", "IR Jt C (°C)": "_ir_jt_c",
                        "IR Gw A (°C)": "_ir_gw_a", "IR Gw B (°C)": "_ir_gw_b", "IR Gw C (°C)": "_ir_gw_c",
                        # PD table columns
                        "PD NF-A (mV)": "_pd_a0", "PD Co-A (mV)": "_pd_a1", "PD Su-A (mV)": "_pd_a2", "PD In-A (mV)": "_pd_a3",
                        "PD NF-B (mV)": "_pd_b0", "PD Co-B (mV)": "_pd_b1", "PD Su-B (mV)": "_pd_b2", "PD In-B (mV)": "_pd_b3",
                        "PD NF-C (mV)": "_pd_c0", "PD Co-C (mV)": "_pd_c1", "PD Su-C (mV)": "_pd_c2", "PD In-C (mV)": "_pd_c3",
                        # Current table columns
                        "I CtRm-A (A)": "_cu_a0", "I NoJt-A (A)": "_cu_a1", "I FrSr-A (A)": "_cu_a2", "I ToLd-A (A)": "_cu_a3",
                        "I CtRm-B (A)": "_cu_b0", "I NoJt-B (A)": "_cu_b1", "I FrSr-B (A)": "_cu_b2", "I ToLd-B (A)": "_cu_b3",
                        "I CtRm-C (A)": "_cu_c0", "I NoJt-C (A)": "_cu_c1", "I FrSr-C (A)": "_cu_c2", "I ToLd-C (A)": "_cu_c3",
                        # Shield current table columns
                        "Sh AG-V1 (A)": "_sh_v10", "Sh AB-V1 (A)": "_sh_v11", "Sh AC-V1 (A)": "_sh_v12",
                        "Sh BG-V2 (A)": "_sh_v20", "Sh CG-V2 (A)": "_sh_v21", "Sh BC-V2 (A)": "_sh_v22",
                    }
                    if db_ok:
                        if st.button("Import to MySQL", type="primary", key="xlsx_import_btn"):
                            import json as _imp_json
                            ok, fail = 0, 0
                            for _, row in df_upload.iterrows():
                                record = {}
                                for xc, dc in col_map.items():
                                    val = row.get(xc)
                                    if pd.isna(val) if not isinstance(val, str) else False:
                                        val = None
                                    record[dc] = val
                                try:
                                    record["inspect_date"] = pd.to_datetime(record["inspect_date"]).date() if record.get("inspect_date") else None
                                except Exception:
                                    record["inspect_date"] = None
                                for fld in ("cross_section", "ambient_temp", "humidity", "latitude", "longitude"):
                                    try:
                                        record[fld] = float(record[fld]) if record.get(fld) is not None else 0.0
                                    except Exception:
                                        record[fld] = 0.0
                                try:
                                    record["load_factor"] = float(record["load_factor"]) if record.get("load_factor") is not None else None
                                except Exception:
                                    record["load_factor"] = None
                                for fld in ("ir_value", "pd_value", "tan_delta"):
                                    try:
                                        record[fld] = float(record[fld]) if record.get(fld) is not None else None
                                    except Exception:
                                        record[fld] = None
                                def _sf(v):
                                    try: return float(v) if v is not None else 0.0
                                    except: return 0.0
                                _ir = {"cj_a": _sf(record.pop("_ir_jt_a", None)),
                                       "cj_b": _sf(record.pop("_ir_jt_b", None)),
                                       "cj_c": _sf(record.pop("_ir_jt_c", None)),
                                       "gw_a": _sf(record.pop("_ir_gw_a", None)),
                                       "gw_b": _sf(record.pop("_ir_gw_b", None)),
                                       "gw_c": _sf(record.pop("_ir_gw_c", None))}
                                if any(v != 0.0 for v in _ir.values()):
                                    record["ir_json"] = _imp_json.dumps(_ir)
                                _pd = {f"a_{i}": _sf(record.pop(f"_pd_a{i}", None)) for i in range(4)}
                                _pd.update({f"b_{i}": _sf(record.pop(f"_pd_b{i}", None)) for i in range(4)})
                                _pd.update({f"c_{i}": _sf(record.pop(f"_pd_c{i}", None)) for i in range(4)})
                                if any(v != 0.0 for v in _pd.values()):
                                    record["pd_json"] = _imp_json.dumps(_pd)
                                _cu = {f"a_{i}": _sf(record.pop(f"_cu_a{i}", None)) for i in range(4)}
                                _cu.update({f"b_{i}": _sf(record.pop(f"_cu_b{i}", None)) for i in range(4)})
                                _cu.update({f"c_{i}": _sf(record.pop(f"_cu_c{i}", None)) for i in range(4)})
                                if any(v != 0.0 for v in _cu.values()):
                                    record["current_json"] = _imp_json.dumps(_cu)
                                _sh = {f"v1_{i}": _sf(record.pop(f"_sh_v1{i}", None)) for i in range(3)}
                                _sh.update({f"v2_{i}": _sf(record.pop(f"_sh_v2{i}", None)) for i in range(3)})
                                if any(v != 0.0 for v in _sh.values()):
                                    record["shield_json"] = _imp_json.dumps(_sh)
                                if db.save_inspection(record): ok += 1
                                else: fail += 1
                            st.success(f"Imported {ok}, failed {fail}")
                            if ok > 0:
                                try:
                                    db.update_manhole_health_scores()  # engine-based per-manhole health
                                except Exception:
                                    pass
                                hi_result = db.calculate_health_scores()
                                if hi_result: db.save_health_scores(hi_result)
                    else:
                        st.info("Connect MySQL to import.")
                except Exception as e:
                    st.error(f"Error: {e}")

    loaded = st.session_state.get("loaded_record", {})

    default_date = loaded.get("inspect_date", datetime.now().date())
    if isinstance(default_date, str):
        from datetime import date as date_type
        try:
            default_date = date_type.fromisoformat(default_date)
        except Exception:
            default_date = datetime.now().date()

    def _shdr(label, color, icon=""):
        st.markdown(
            f'<div style="background:{color};color:white;padding:3px 10px;border-radius:4px;'
            f'font-size:12px;font-weight:700;margin:4px 0 3px 0;letter-spacing:0.3px;">'
            f'{icon + " " if icon else ""}{label}</div>',
            unsafe_allow_html=True)

    import json as _json
    _ek = str(loaded.get("id", "new"))

    _cond_opts = ["— Select —", "Normal", "Monitor", "Abnormal"]
    _vi_colors = {"Normal": "#3498db", "Monitor": "#f39c12", "Abnormal": "#e74c3c",
                  "— Select —": "#95a5a6", "": "#95a5a6"}
    def _vi_bar(val):
        c = _vi_colors.get(val, "#95a5a6")
        return f'<div style="height:3px;background:{c};border-radius:2px;margin-top:-12px;margin-bottom:4px;"></div>'
    def _vi_sel(col, default, key):
        with col:
            val = st.selectbox("Cond", _cond_opts,
                               index=_cond_opts.index(default) if default in _cond_opts else 0,
                               key=key, label_visibility="collapsed")
            st.markdown(_vi_bar(val), unsafe_allow_html=True)
        return val

    def _worst3(*vals):
        rank = {"Abnormal": 2, "Monitor": 1, "Normal": 0}
        present = [v for v in vals if v in rank]
        return max(present, key=lambda s: rank[s]) if present else "Normal"

    def _overall_badge(label, status):
        _badge_colors = {"Normal": "#27ae60", "Monitor": "#f39c12", "Abnormal": "#e74c3c"}
        c = _badge_colors.get(status, "#95a5a6")
        st.markdown(
            f'<span style="font-size:12px;color:#555;font-weight:600;">{label}: </span>'
            f'<span style="background:{c};color:white;padding:3px 11px;border-radius:5px;'
            f'font-size:12px;font-weight:700;letter-spacing:0.3px;'
            f'display:inline-block;vertical-align:middle;">{status.upper()}</span>',
            unsafe_allow_html=True)

    # IR thermography: phase-to-phase delta-T (NETA MTS-2019 — compare similar components).
    # A phase hotter than the coolest phase by >15C = Abnormal, >8C = Monitor.
    def _ir_phase_statuses(df):
        try:
            temps = [max(float(df.iloc[i]["Cable Joint (°C)"]),
                         float(df.iloc[i]["Ground wire (°C)"])) for i in range(3)]
        except Exception:
            return ["Normal", "Normal", "Normal"]
        ref = min(temps)
        return ["Abnormal" if (t - ref) > 15 else ("Monitor" if (t - ref) > 8 else "Normal")
                for t in temps]

    # PD: worst of surface / internal amplitude (mV) — internal/surface are the damaging patterns
    def _pdmv_status(su, intl):
        try:
            w = max(float(su), float(intl))
        except Exception:
            return "Normal"
        return "Abnormal" if w > 10 else ("Monitor" if w > 1 else "Normal")

    # Current: source-to-load imbalance per phase
    def _cur_status(src, load):
        try:
            src, load = float(src), float(load)
        except Exception:
            return "Normal"
        if src <= 0:
            return "Normal"
        imb = abs(src - load) / src * 100
        return "Abnormal" if imb > 10 else ("Monitor" if imb > 5 else "Normal")

    # ════════════════════════════════════════════════════════════
    # MAIN FORM — 3 columns side by side
    # ════════════════════════════════════════════════════════════
    # CSS uses the real Streamlit 1.58 testid "stLayoutWrapper" (not
    # stVerticalBlockBorderWrapper which no longer exists in this version).
    # Scoped under .st-key-form_row to avoid touching other column blocks.
    st.markdown("""<style>
    /* Equal-height columns: stHorizontalBlock stretch (scoped to form row) */
    .st-key-form_row [data-testid="stHorizontalBlock"] { align-items:stretch !important; }

    /* Height chain: stColumn inner blocks must fill the stretched column */
    .st-key-form_row [data-testid="stColumn"]>[data-testid="stVerticalBlock"] {
        height:100% !important; }
    .st-key-form_row [data-testid="stColumn"]>[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"] {
        height:100% !important; }

    /* Key container: flex column so last child can grow */
    .st-key-form_col1,.st-key-form_col2,.st-key-form_col3 {
        height:100% !important; display:flex !important; flex-direction:column !important; }

    /* Last section box (stLayoutWrapper): absorbs remaining space.
       Column 3's last box (Responsibility) is intentionally excluded —
       it stays auto-sized to its content; any leftover height in column 3
       collects as plain space below the box rather than stretching it. */
    .st-key-form_col1>[data-testid="stLayoutWrapper"]:last-child,
    .st-key-form_col2>[data-testid="stLayoutWrapper"]:last-child { flex:1 1 auto !important; }

    /* Inner stVerticalBlock of last section box: fill and spread rows evenly
       (col1/col2 only — see note above for col3). */
    .st-key-form_col1>[data-testid="stLayoutWrapper"]:last-child>[data-testid="stVerticalBlock"],
    .st-key-form_col2>[data-testid="stLayoutWrapper"]:last-child>[data-testid="stVerticalBlock"] {
        height:100% !important;
        display:flex !important; flex-direction:column !important;
        justify-content:space-between !important; }

    /* Responsibility box rows: light dividers + bolder labels for
       readability; no forced stretching — the box keeps its natural size. */
    .st-key-form_col3>[data-testid="stLayoutWrapper"]:last-child
      >[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]:not(:last-child) {
        border-bottom:1px solid #eef1f4; padding:2px 0; }
    .st-key-form_col3>[data-testid="stLayoutWrapper"]:last-child
      >[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]:last-child {
        padding:6px 0 0 0; }
    .st-key-form_col3>[data-testid="stLayoutWrapper"]:last-child
      >[data-testid="stVerticalBlock"]>[data-testid="stLayoutWrapper"]:not(:last-child)
      [data-testid="stCaptionContainer"] p {
        font-size:13px !important; font-weight:600 !important; }
    </style>""", unsafe_allow_html=True)

    with st.container(key="form_row"):
        _fc1, _fc2, _fc3 = st.columns([1.1, 1.1, 1])


    # ── COLUMN 1: General Info ───────────────────────────────────
    with _fc1, st.container(key="form_col1", border=False):
        with st.container(border=True):
            _shdr("General Information", "#1565c0", "📋")
            manhole_name     = st.text_input("Manhole name", value=loaded.get("manhole_name", ""))
            manhole_location = st.text_input("Manhole location", value=loaded.get("manhole_location", ""))
            _gll1, _gll2 = st.columns(2)
            with _gll1:
                latitude  = st.number_input("Latitude",  value=float(loaded.get("latitude")  or 0.0),
                                            format="%.6f", step=0.000001)
            with _gll2:
                longitude = st.number_input("Longitude", value=float(loaded.get("longitude") or 0.0),
                                            format="%.6f", step=0.000001)
            _gi1, _gi2 = st.columns(2)
            with _gi1:
                _zone_opts = list(zone_data.ZONES.keys()) if hasattr(zone_data, 'ZONES') else [f"Zone {i}" for i in range(1, 10)]
                zone_sel = st.selectbox("Zone", _zone_opts,
                                        index=_zone_opts.index(loaded.get("zone", _zone_opts[0]))
                                        if loaded.get("zone") in _zone_opts else 0)
                cable_code = st.text_input("Cable code", value=loaded.get("cable_code", ""))
                cable_type = st.text_input("Cable type", value=loaded.get("cable_type", ""))
            with _gi2:
                feeder_name = st.text_input("Feeder name", value=loaded.get("feeder_name") or "")
                _phase_m = re.match(r'.*-([ABC])$', feeder_name.strip().upper())
                phase_sel = _phase_m.group(1) if _phase_m else (loaded.get("phase", "") or "")
                cable_mfg = st.text_input("Manufacturer", value=loaded.get("cable_mfg", ""))
            _gi3, _gi4, _gi5 = st.columns(3)
            with _gi3:
                cross_section = st.number_input("Cross-sec (mm²)", min_value=0.0, step=0.1,
                                                value=float(loaded.get("cross_section") or 0.0))
            with _gi4:
                mfg_year = st.text_input("Mfg year", value=loaded.get("mfg_year", ""))
            with _gi5:
                inspect_date = st.date_input("Inspect date", default_date)
            _gi6, _gi7 = st.columns(2)
            with _gi6:
                ambient_temp = st.number_input("Temp (°C)", min_value=0.0, step=0.1,
                                               value=float(loaded.get("ambient_temp") or 0.0))
            with _gi7:
                humidity = st.number_input("Humidity (%)", min_value=0.0, max_value=100.0, step=0.1,
                                           value=float(loaded.get("humidity") or 0.0))

        with st.container(border=True):
            _shdr("Splicing Joint & Link Box", "#00695c", "🔗")
            _jt_all_opts = [
                "No splices",
                "Conductor splices straight through cable",
                "Conductor splices cross bond cable",
                "Conductor splices solidly ground cable",
                "Conductor splices isolated ground cable",
                "Shield cross bond cable",
            ]
            _jt_loaded_set = set((loaded.get("joint_type") or "").split(", ")) if loaded.get("joint_type") else set()
            _jt_default = [o for o in _jt_all_opts if o in _jt_loaded_set]
            joint_type = ", ".join(
                st.multiselect(
                    "Splice / bonding configuration",
                    _jt_all_opts,
                    default=_jt_default,
                    key=f"jt_{_ek}",
                    placeholder="Select splice / bonding type(s)",
                )
            )
            note_splicing = st.text_input("Note", value=loaded.get("note_splicing") or "", key=f"note_splicing_{_ek}")
            has_joint = st.checkbox("Has joint", value=bool(int(loaded.get("has_joint") or 0)))
            st.markdown('<span style="font-size:11px;color:#555;">Link box status</span>', unsafe_allow_html=True)
            _lb_cols = st.columns(3)
            link_box_a = _vi_sel(_lb_cols[0], loaded.get("link_box_a", "Normal"), f"lb_a_{_ek}")
            link_box_b = _vi_sel(_lb_cols[1], loaded.get("link_box_b", "Normal"), f"lb_b_{_ek}")
            link_box_c = _vi_sel(_lb_cols[2], loaded.get("link_box_c", "Normal"), f"lb_c_{_ek}")
            _overall_badge("Overall", _worst3(link_box_a, link_box_b, link_box_c))
            note_link_box = st.text_input("Note", value=loaded.get("note_link_box") or "", key=f"note_link_box_{_ek}")

    # ── COLUMN 2: Visual Inspection + Current + Shield ───────────
    with _fc2, st.container(key="form_col2", border=False):
        _PH_C = {"A": "#dc3545", "B": "#ffc107", "C": "#2196f3"}

        def _vi_sel_ph(col, default, key, ph):
            with col:
                val = st.selectbox("Cond", _cond_opts,
                                   index=_cond_opts.index(default) if default in _cond_opts else 0,
                                   key=key, label_visibility="collapsed")
                st.markdown(_vi_bar(val), unsafe_allow_html=True)
            return val

        with st.container(border=True):
            _shdr("Cable Visual Inspection", "#2e7d32", "👁")
            _vh = st.columns(3)
            _vh[0].markdown(
                '<div style="background:#dc3545;color:white;border-radius:4px;padding:2px 0;'
                'text-align:center;font-size:11px;font-weight:700;">Ph A</div>', unsafe_allow_html=True)
            _vh[1].markdown(
                '<div style="background:#ffc107;color:#333;border-radius:4px;padding:2px 0;'
                'text-align:center;font-size:11px;font-weight:700;">Ph B</div>', unsafe_allow_html=True)
            _vh[2].markdown(
                '<div style="background:#2196f3;color:white;border-radius:4px;padding:2px 0;'
                'text-align:center;font-size:11px;font-weight:700;">Ph C</div>', unsafe_allow_html=True)
            st.markdown('<span style="font-size:11px;color:#555;">Cable jackets</span>', unsafe_allow_html=True)
            _r0 = st.columns(3)
            vi_a = _vi_sel_ph(_r0[0], loaded.get("visual_jacket_a","— Select —"), f"vi_jacket_a_{_ek}", "A")
            vi_b = _vi_sel_ph(_r0[1], loaded.get("visual_jacket_b","— Select —"), f"vi_jacket_b_{_ek}", "B")
            vi_c = _vi_sel_ph(_r0[2], loaded.get("visual_jacket_c","— Select —"), f"vi_jacket_c_{_ek}", "C")
            st.markdown('<span style="font-size:11px;color:#555;">Cable joints</span>', unsafe_allow_html=True)
            _r1 = st.columns(3)
            vi_joint_a = _vi_sel_ph(_r1[0], loaded.get("visual_joint_a","— Select —"), f"vi_joint_a_{_ek}", "A")
            vi_joint_b = _vi_sel_ph(_r1[1], loaded.get("visual_joint_b","— Select —"), f"vi_joint_b_{_ek}", "B")
            vi_joint_c = _vi_sel_ph(_r1[2], loaded.get("visual_joint_c","— Select —"), f"vi_joint_c_{_ek}", "C")
            st.markdown('<span style="font-size:11px;color:#555;">Shield grounding</span>', unsafe_allow_html=True)
            _r2 = st.columns(3)
            vi_shield_a = _vi_sel_ph(_r2[0], loaded.get("visual_shield_a","— Select —"), f"vi_shield_a_{_ek}", "A")
            vi_shield_b = _vi_sel_ph(_r2[1], loaded.get("visual_shield_b","— Select —"), f"vi_shield_b_{_ek}", "B")
            vi_shield_c = _vi_sel_ph(_r2[2], loaded.get("visual_shield_c","— Select —"), f"vi_shield_c_{_ek}", "C")
            _overall_badge("Overall", _worst3(vi_a, vi_b, vi_c, vi_joint_a, vi_joint_b, vi_joint_c,
                                               vi_shield_a, vi_shield_b, vi_shield_c))
            note_visual = st.text_input("Remark", value=loaded.get("note_visual") or "", key=f"note_visual_{_ek}")

        with st.container(border=True):
            _shdr("Current Measuring", "#283593", "⚡")
            st.caption("Enter measured currents (A) — condition is auto-analyzed.")
            try: _cu_d = _json.loads(loaded.get("current_json") or "{}")
            except Exception: _cu_d = {}
            curr_data = {
                "Measurement": ["Control room", "No Joint", "From Source", "To load"],
                "Ph A": [_cu_d.get(f"a_{i}",0.0) for i in range(4)],
                "Ph B": [_cu_d.get(f"b_{i}",0.0) for i in range(4)],
                "Ph C": [_cu_d.get(f"c_{i}",0.0) for i in range(4)],
            }
            curr_df_edit = st.data_editor(pd.DataFrame(curr_data), hide_index=True,
                           key=f"curr_editor_{_ek}", use_container_width=True, height=200)

            _shdr("Shield Current (Amp)", "#283593")
            try: _sh_d_raw = _json.loads(loaded.get("shield_json") or "{}")
            except Exception: _sh_d_raw = {}
            if "ag" in _sh_d_raw or "ab" in _sh_d_raw:
                _sh_d = _sh_d_raw  # already the new 9-combo schema
            else:
                # Legacy 6-combo schema: map old keys onto the new ones, default the 3 new combos to 0.0
                _sh_d = {
                    "ag": _sh_d_raw.get("v1_0", 0.0), "ab": _sh_d_raw.get("v1_1", 0.0), "ac": _sh_d_raw.get("v1_2", 0.0),
                    "bg": _sh_d_raw.get("v2_0", 0.0), "cg": _sh_d_raw.get("v2_1", 0.0), "bc": _sh_d_raw.get("v2_2", 0.0),
                    "ca": 0.0, "cb": 0.0, "ba": 0.0,
                }
            shield_data = {
                "Combo 1": ["A-G", "A-B", "A-C"],
                "Val 1 (A)": [_sh_d.get("ag", 0.0), _sh_d.get("ab", 0.0), _sh_d.get("ac", 0.0)],
                "Combo 2": ["B-G", "B-C", "C-B"],
                "Val 2 (A)": [_sh_d.get("bg", 0.0), _sh_d.get("bc", 0.0), _sh_d.get("cb", 0.0)],
                "Combo 3": ["C-G", "C-A", "B-A"],
                "Val 3 (A)": [_sh_d.get("cg", 0.0), _sh_d.get("ca", 0.0), _sh_d.get("ba", 0.0)],
            }
            sh_df_edit = st.data_editor(pd.DataFrame(shield_data), disabled=["Combo 1", "Combo 2", "Combo 3"],
                           hide_index=True, key=f"shield_editor_{_ek}", use_container_width=True, height=165)

            try:
                current_a = _cur_status(curr_df_edit.iloc[2]["Ph A"], curr_df_edit.iloc[3]["Ph A"])
                current_b = _cur_status(curr_df_edit.iloc[2]["Ph B"], curr_df_edit.iloc[3]["Ph B"])
                current_c = _cur_status(curr_df_edit.iloc[2]["Ph C"], curr_df_edit.iloc[3]["Ph C"])
            except Exception:
                current_a = current_b = current_c = "Normal"
            _overall_badge("Overall", _worst3(current_a, current_b, current_c))
            note_current = st.text_input("Remark", value=loaded.get("note_current") or "", key=f"note_current_{_ek}")

    # ── COLUMN 3: IR + PD + Responsibility ────────────────────────
    with _fc3, st.container(key="form_col3", border=False):
        with st.container(border=True):
            _shdr("Infrared Thermography", "#e65100", "🌡")
            st.caption("Enter measured temperatures — condition is auto-analyzed.")
            try: _ir_d = _json.loads(loaded.get("ir_json") or "{}")
            except Exception: _ir_d = {}
            ir_data = {
                "Phase": ["Ph A", "Ph B", "Ph C"],
                "Cable Joint (°C)": [_ir_d.get("cj_a",0.0), _ir_d.get("cj_b",0.0), _ir_d.get("cj_c",0.0)],
                "Ground wire (°C)": [_ir_d.get("gw_a",0.0), _ir_d.get("gw_b",0.0), _ir_d.get("gw_c",0.0)],
            }
            ir_df_edit = st.data_editor(pd.DataFrame(ir_data), disabled=["Phase"], hide_index=True,
                           key=f"ir_editor_{_ek}", use_container_width=True, height=165)
            ir_status_a, ir_status_b, ir_status_c = _ir_phase_statuses(ir_df_edit)
            _overall_badge("Overall", _worst3(ir_status_a, ir_status_b, ir_status_c))
            note_ir = st.text_input("Remark", value=loaded.get("note_ir") or "", key=f"note_ir_{_ek}")

        with st.container(border=True):
            _shdr("Partial Discharge", "#6a1b9a", "⚡")
            st.caption("Enter measured PD amplitudes (mV) — condition is auto-analyzed.")
            try: _pd_d = _json.loads(loaded.get("pd_json") or "{}")
            except Exception: _pd_d = {}
            pd_data = {
                "Pattern": ["Not found", "Corona", "Surface", "Internal"],
                "Ph A (mV)": [_pd_d.get(f"a_{i}",0.0) for i in range(4)],
                "Ph B (mV)": [_pd_d.get(f"b_{i}",0.0) for i in range(4)],
                "Ph C (mV)": [_pd_d.get(f"c_{i}",0.0) for i in range(4)],
            }
            pd_df_edit = st.data_editor(pd.DataFrame(pd_data), disabled=["Pattern"], hide_index=True,
                           key=f"pd_editor_{_ek}", use_container_width=True, height=200)
            try:
                pd_status_a = _pdmv_status(pd_df_edit.iloc[2]["Ph A (mV)"], pd_df_edit.iloc[3]["Ph A (mV)"])
                pd_status_b = _pdmv_status(pd_df_edit.iloc[2]["Ph B (mV)"], pd_df_edit.iloc[3]["Ph B (mV)"])
                pd_status_c = _pdmv_status(pd_df_edit.iloc[2]["Ph C (mV)"], pd_df_edit.iloc[3]["Ph C (mV)"])
            except Exception:
                pd_status_a = pd_status_b = pd_status_c = "Normal"
            _overall_badge("Overall", _worst3(pd_status_a, pd_status_b, pd_status_c))
            note_pd = st.text_input("Remark", value=loaded.get("note_pd") or "", key=f"note_pd_{_ek}")

        with st.container(border=True):
            _shdr("Responsibility", "#37474f", "✍")
            _RCOLS = [1.5, 2, 2, 2]
            _rh = st.columns(_RCOLS)
            for _rc2, _rl in zip(_rh, ["", "Inspected", "Witnessed", "Reviewed"]):
                _rc2.markdown(f"<small><b>{_rl}</b></small>", unsafe_allow_html=True)
            for _row_lbl, _ks in [("Company", "company"), ("Name", "name")]:
                _rrow = st.columns(_RCOLS)
                _rrow[0].caption(_row_lbl)
                _rrow[1].text_input("", key=f"resp_{_ks}_ins", label_visibility="collapsed")
                _rrow[2].text_input("", key=f"resp_{_ks}_wit", label_visibility="collapsed")
                _rrow[3].text_input("", key=f"resp_{_ks}_rev", label_visibility="collapsed")
            _rdate = st.columns(_RCOLS)
            _rdate[0].caption("Date")
            with _rdate[1]: st.date_input("", key="resp_date_ins", label_visibility="collapsed")
            with _rdate[2]: st.date_input("", key="resp_date_wit", label_visibility="collapsed")
            with _rdate[3]: st.date_input("", key="resp_date_rev", label_visibility="collapsed")
            _rsig = st.columns(_RCOLS)
            _rsig[0].caption("Signature")
            for _sig_col, _sig_key in zip(_rsig[1:], ["resp_sig_ins", "resp_sig_wit", "resp_sig_rev"]):
                with _sig_col:
                    _sf = st.file_uploader("", type=["png","jpg","jpeg"],
                                           key=_sig_key, label_visibility="collapsed")
                    if _sf:
                        st.image(_sf, width=80)

    # ── Save logic (after all column widgets are collected) ───────
    if _save_clicked:
        def _ir_to_json(df):
            try:
                return _json.dumps({
                    "cj_a": float(df.iloc[0]["Cable Joint (°C)"]), "cj_b": float(df.iloc[1]["Cable Joint (°C)"]),
                    "cj_c": float(df.iloc[2]["Cable Joint (°C)"]), "gw_a": float(df.iloc[0]["Ground wire (°C)"]),
                    "gw_b": float(df.iloc[1]["Ground wire (°C)"]), "gw_c": float(df.iloc[2]["Ground wire (°C)"]),
                })
            except Exception: return None
        def _pd_to_json(df):
            try:
                return _json.dumps({f"{ph}_{i}": float(df.iloc[i][f"Ph {ph.upper()} (mV)"])
                                    for ph in "abc" for i in range(4)})
            except Exception: return None
        def _cu_to_json(df):
            try:
                return _json.dumps({f"{ph}_{i}": float(df.iloc[i][f"Ph {ph.upper()}"])
                                    for ph in "abc" for i in range(4)})
            except Exception: return None
        def _sh_to_json(df):
            try:
                return _json.dumps({
                    "ag": float(df.iloc[0]["Val 1 (A)"]), "ab": float(df.iloc[1]["Val 1 (A)"]), "ac": float(df.iloc[2]["Val 1 (A)"]),
                    "bg": float(df.iloc[0]["Val 2 (A)"]), "bc": float(df.iloc[1]["Val 2 (A)"]), "cb": float(df.iloc[2]["Val 2 (A)"]),
                    "cg": float(df.iloc[0]["Val 3 (A)"]), "ca": float(df.iloc[1]["Val 3 (A)"]), "ba": float(df.iloc[2]["Val 3 (A)"]),
                })
            except Exception: return None

        record = {
            "zone": zone_sel,
            "manhole_name": manhole_name,
            "manhole_location": manhole_location,
            "feeder_name": feeder_name.strip() or None,
            "phase": phase_sel or None,
            "cable_code": cable_code,
            "cable_type": cable_type,
            "cable_mfg": cable_mfg,
            "cross_section": cross_section,
            "mfg_year": mfg_year,
            "inspect_date": inspect_date,
            "ambient_temp": ambient_temp,
            "humidity": humidity,
            "joint_type": joint_type,
            "note_splicing": note_splicing,
            "note_link_box": note_link_box,
            "has_joint": int(has_joint),
            "link_box_a": link_box_a,
            "link_box_b": link_box_b,
            "link_box_c": link_box_c,
            "visual_jacket_a": vi_a,
            "visual_jacket_b": vi_b,
            "visual_jacket_c": vi_c,
            "visual_joint_a": vi_joint_a,
            "visual_joint_b": vi_joint_b,
            "visual_joint_c": vi_joint_c,
            "visual_shield_a": vi_shield_a,
            "visual_shield_b": vi_shield_b,
            "visual_shield_c": vi_shield_c,
            "note_visual": note_visual,
            "ir_status_a": ir_status_a,
            "ir_status_b": ir_status_b,
            "ir_status_c": ir_status_c,
            "note_ir": note_ir,
            "pd_status_a": pd_status_a,
            "pd_status_b": pd_status_b,
            "pd_status_c": pd_status_c,
            "note_pd": note_pd,
            "current_a": current_a,
            "current_b": current_b,
            "current_c": current_c,
            "note_current": note_current,
            "latitude": latitude,
            "longitude": longitude,
            "ir_json": _ir_to_json(ir_df_edit),
            "pd_json": _pd_to_json(pd_df_edit),
            "current_json": _cu_to_json(curr_df_edit),
            "shield_json": _sh_to_json(sh_df_edit),
        }
        if db_ok:
            if db.save_inspection(record):
                try:
                    db.update_manhole_health_scores()  # engine-based per-manhole health
                except Exception:
                    pass
                st.success("Inspection report saved to MySQL database!")
                st.session_state.pop("loaded_record", None)
            else:
                st.error("Failed to save to database.")
        else:
            st.session_state["last_inspection"] = record
            st.success("Saved to session (MySQL not connected).")

# ==========================================
# Page 2: Manhole GPS Mapping
# ==========================================
elif page == "Manhole GPS Mapping":
    _gps_t1, _gps_t2 = st.columns([5, 1])
    with _gps_t1:
        st.title("Underground Cable Network Map")
    with _gps_t2:
        if st.button("← Back to Overview", use_container_width=True, key="gps_back"):
            _goto("Overview")
    st.markdown("---")

    db_ok = db.is_connected()

    # Zone filter + map controls
    zone_names = [z for z in zone_data.get_zone_names()[1:] if z not in zone_data.FEEDERS]
    if "zone_multiselect" not in st.session_state:
        st.session_state["zone_multiselect"] = zone_names[:]
    selected_zones = st.session_state.get("zone_multiselect", zone_names[:])

    # Load all manholes then filter by selected checkboxes
    if db_ok:
        df_all = db.get_manholes_df()
    else:
        df_all = zone_data.get_default_manholes_df()

    if selected_zones and not df_all.empty:
        _feeders = zone_data.FEEDERS
        regular = [z for z in selected_zones if z not in _feeders]
        feeders = [z for z in selected_zones if z in _feeders]
        mask = pd.Series([False] * len(df_all), index=df_all.index)
        if regular and "Zone" in df_all.columns:
            mask = mask | df_all["Zone"].isin(regular)
        if feeders and "Feeder" in df_all.columns:
            mask = mask | df_all["Feeder"].isin(feeders)
        df_map = df_all[mask].reset_index(drop=True)
    else:
        df_map = df_all.iloc[0:0].copy() if not df_all.empty else df_all

    map_df = df_map

    map_container = st.container()

    with map_container:
        _col_map, _col_ctrl = st.columns([3, 1])

        with _col_ctrl:
            st.markdown("**🔍 Find manhole by name**")
            _all_mh_names = (
                sorted(df_all["Name"].dropna().unique().tolist())
                if not df_all.empty and "Name" in df_all.columns else []
            )
            st.selectbox(
                "",
                options=_all_mh_names,
                index=None,
                placeholder="🔍 Find manhole by name...",
                key="map_search_name",
                label_visibility="collapsed",
            )
            st.markdown("**⚙️ Setting**")
            _zf_sel, _zf_clr = st.columns(2)
            with _zf_sel:
                if st.button("All", key="zone_select_all", use_container_width=True):
                    st.session_state["zone_multiselect"] = zone_names[:]
                    _persist_map_prefs()
                    st.rerun()
            with _zf_clr:
                if st.button("Clear", key="zone_clear_all", use_container_width=True):
                    st.session_state["zone_multiselect"] = []
                    _persist_map_prefs()
                    st.rerun()
            selected_zones = st.multiselect(
                "Zones",
                options=zone_names,
                default=st.session_state.get("zone_multiselect", zone_names[:]),
                key="zone_multiselect",
                placeholder="Select zones to display...",
                label_visibility="collapsed",
                on_change=_persist_map_prefs,
            )
            show_icons = st.checkbox("Show manhole icons", value=True, key="map_show_icons", on_change=_persist_map_prefs)
            show_zone_labels = st.checkbox("Show zone labels", value=True, key="map_show_zone_labels", on_change=_persist_map_prefs)
            filter_normal = st.checkbox("🟢 Normal", value=True, key="map_filter_normal", on_change=_persist_map_prefs)
            filter_monitor = st.checkbox("🟠 Monitor", value=True, key="map_filter_monitor", on_change=_persist_map_prefs)
            filter_abnormal = st.checkbox("🔴 Abnormal", value=True, key="map_filter_abnormal", on_change=_persist_map_prefs)

        if map_df.empty or "Latitude" not in map_df.columns or "Longitude" not in map_df.columns:
            valid_df = pd.DataFrame()
        else:
            map_df["Latitude"] = pd.to_numeric(map_df["Latitude"], errors='coerce')
            map_df["Longitude"] = pd.to_numeric(map_df["Longitude"], errors='coerce')
            valid_df = map_df[
                pd.notna(map_df["Latitude"]) &
                pd.notna(map_df["Longitude"]) &
                (map_df["Latitude"] != 0.0) &
                (map_df["Longitude"] != 0.0)
            ].copy()

        icon_color_map = {"Normal": "green", "Monitor": "orange", "Abnormal": "red"}
        badge_color_map = {"Normal": "#2ea44f", "Monitor": "#ffc107", "Abnormal": "#dc3545"}
        zone_line_colors = {
            "Zone 1": "#e74c3c",
            "Zone 2": "#3498db",
            "Zone 3": "#2ecc71",
            "Zone 4": "#f39c12",
            "Zone 5": "#9b59b6",
            "Zone 6": "#1abc9c",
            "Zone 7": "#e67e22",
            "Zone 8": "#34495e",
            "Zone 9": "#e91e63",
        }
        _fallback_colors = ["#c0392b","#2980b9","#27ae60","#d35400","#8e44ad",
                             "#16a085","#f1c40f","#7f8c8d","#e91e63","#00bcd4"]

        if valid_df.empty:
            st.info("No GPS coordinates to display.")
        else:
            avg_lat = valid_df["Latitude"].astype(float).mean()
            avg_lon = valid_df["Longitude"].astype(float).mean()

            _selected_name = st.session_state.get("map_search_name")
            _found_row = None
            if _selected_name and "Name" in valid_df.columns:
                _match = valid_df[valid_df["Name"] == _selected_name]
                if not _match.empty:
                    _found_row = _match.iloc[0]

            if _found_row is not None:
                map_center = [float(_found_row["Latitude"]), float(_found_row["Longitude"])]
                map_zoom = 17
            else:
                map_center = [avg_lat, avg_lon]
                map_zoom = 14
            m = folium.Map(location=map_center, zoom_start=map_zoom, control_scale=True)
            m.get_root().html.add_child(folium.Element("""<style>
@keyframes mh-found-pulse {
    0%   { transform: translate(-50%,-50%) scale(0.6); opacity: 0.9; }
    70%  { transform: translate(-50%,-50%) scale(1.6); opacity: 0; }
    100% { transform: translate(-50%,-50%) scale(0.6); opacity: 0; }
}
.mh-found-ring {
    position: absolute; top: 50%; left: 50%;
    width: 52px; height: 52px; border-radius: 50%;
    background: radial-gradient(circle, rgba(40,200,100,0.80) 0%, rgba(20,160,60,0.35) 45%, transparent 70%);
    animation: mh-found-pulse 1.6s ease-out infinite;
}
.mh-found-ring-delay {
    animation-delay: 0.8s;
}
</style>"""))

            zones_in_data = sorted(valid_df["Zone"].unique()) if "Zone" in valid_df.columns else ["All"]

            show_icons = st.session_state.get("map_show_icons", True)
            show_zone_labels = st.session_state.get("map_show_zone_labels", True)

            lines_df = valid_df.copy()
            _allowed = set()
            if st.session_state.get("map_filter_normal", True):   _allowed.add("Normal")
            if st.session_state.get("map_filter_monitor", True):  _allowed.add("Monitor")
            if st.session_state.get("map_filter_abnormal", True): _allowed.add("Abnormal")
            if "Status" in valid_df.columns:
                valid_df = valid_df[valid_df["Status"].isin(_allowed)]
            _mh_issues = db.get_manhole_issues() if db_ok else {}

            marker_layer = folium.FeatureGroup(name="Manholes")
            if show_icons:
                marker_layer.add_to(m)

            # Build cross-phase health lookup: "prefix-num" -> {phase -> {status, health}}
            _phase_map = {}
            for _, _pr in lines_df.iterrows():
                _pn = str(_pr.get("Name", ""))
                _pm_b = re.match(r"(.*)-([A-C])-(\d+)$", _pn)
                if _pm_b:
                    _ppfx, _pph, _pnum = _pm_b.group(1), _pm_b.group(2), _pm_b.group(3)
                    _pgrp = f"{_ppfx}-{_pnum}"
                    _phv = _pr.get("Health Score", 0.0)
                    _phs = float(_phv) if _phv not in ("", None) and not pd.isna(_phv) else 0.0
                    _phase_map.setdefault(_pgrp, {})[_pph] = {
                        "status": str(_pr.get("Status", "Normal")),
                        "health": _phs,
                    }

            def _mh_offset_coords(coords, offset_m):
                if abs(offset_m) < 0.01 or len(coords) < 2:
                    return coords
                _cos = math.cos(math.radians(sum(c[0] for c in coords) / len(coords)))
                result = []
                n = len(coords)
                for i in range(n):
                    lat, lon = coords[i][0], coords[i][1]
                    if i == 0:
                        dlat, dlon = coords[1][0]-lat, coords[1][1]-lon
                    elif i == n-1:
                        dlat, dlon = lat-coords[i-1][0], lon-coords[i-1][1]
                    else:
                        dlat, dlon = coords[i+1][0]-coords[i-1][0], coords[i+1][1]-coords[i-1][1]
                    dy_m = dlat * 111000.0
                    dx_m = dlon * 111000.0 * _cos
                    seg_m = math.sqrt(dy_m**2 + dx_m**2)
                    if seg_m < 1e-6:
                        result.append([lat, lon])
                        continue
                    result.append([
                        lat + (-dx_m / seg_m) * offset_m / 111000.0,
                        lon + (dy_m  / seg_m) * offset_m / (111000.0 * _cos),
                    ])
                return result
            _mh_ph_offsets = {"A": 5.0, "B": 0.0, "C": -5.0}

            for zone in zones_in_data:
                zone_df = valid_df[valid_df["Zone"] == zone] if "Zone" in valid_df.columns else valid_df
                zone_lines_df = lines_df[lines_df["Zone"] == zone] if "Zone" in lines_df.columns else lines_df
                # Order manholes along the route by the trailing number in their
                # name (MH-Z2-01, -02, …) so the line follows the cable path in
                # sequence. Without this the polyline used arbitrary row order,
                # which drew a segment straight from the first manhole to the last.
                if "Name" in zone_lines_df.columns and not zone_lines_df.empty:
                    def _mh_seq(_n):
                        _m = re.search(r"(\d+)$", str(_n))
                        return int(_m.group(1)) if _m else 0
                    _sort_cols = (["Feeder"] if "Feeder" in zone_lines_df.columns else []) + ["_seq"]
                    zone_lines_df = zone_lines_df.assign(_seq=zone_lines_df["Name"].map(_mh_seq)).sort_values(_sort_cols)
                zone_coords = []
                feeder_coords = {}
                feeder_phase  = {}

                statuses = zone_lines_df["Status"].tolist() if "Status" in zone_lines_df.columns else ["Normal"]
                if "Abnormal" in statuses:
                    zone_status = "Abnormal"
                elif "Monitor" in statuses:
                    zone_status = "Monitor"
                else:
                    zone_status = "Normal"

                for _, row in zone_lines_df.iterrows():
                    lat = float(row["Latitude"])
                    lon = float(row["Longitude"])
                    zone_coords.append([lat, lon])
                    _f_key = str(row.get("Feeder", "")).strip() or zone
                    feeder_coords.setdefault(_f_key, []).append([lat, lon])
                    if _f_key not in feeder_phase:
                        feeder_phase[_f_key] = str(row.get("Phase", "")).strip().upper()

                for _, row in zone_df.iterrows():
                    lat = float(row["Latitude"])
                    lon = float(row["Longitude"])
                    status = str(row.get("Status", "Normal"))
                    health_val = row.get("Health Score", 0.0)
                    health = float(health_val) if not pd.isna(health_val) and health_val != "" else 0.0
                    last_insp = str(row.get("Last Inspected", "")) or "Not inspected"
                    badge_col = badge_color_map.get(status, "#2ea44f")
                    has_joint = int(row.get("Has Joint", 0)) if row.get("Has Joint") not in ("", None) else 0

                    _feeder_val = str(row.get("Feeder", "")).strip() or "—"
                    _issues = _mh_issues.get(str(row.get("Name", "")), [])
                    popup_html = _mh_popup_html(
                        row.get("Name", "—"), has_joint, status, zone, _feeder_val, last_insp, health, _issues
                    )

                    _m_bg = {"Normal": "#27ae60", "Monitor": "#ff8c00", "Abnormal": "#dc3545"}.get(status, "#27ae60")
                    _z = {"Abnormal": 2000, "Monitor": 1000, "Normal": 0}.get(status, 0)
                    _feeder_lbl = str(row.get("Feeder", "")) or zone
                    _m_html = (
                        f'<div class="mh-wrap" style="display:flex;flex-direction:column;align-items:center;transform-origin:top center;">'
                        f'<div class="mh-circle" style="width:26px;height:26px;border-radius:50%;'
                        f'background:{_m_bg};border:2px solid white;'
                        f'box-shadow:0 1px 4px rgba(0,0,0,0.4);'
                        f'display:flex;align-items:center;justify-content:center;'
                        f'font-weight:bold;font-size:13px;color:white;font-family:sans-serif;">'
                        f'{"★" if has_joint else "M"}</div>'
                        f'<div class="mh-feeder-lbl" style="display:none;margin-top:2px;'
                        f'font-size:9px;font-weight:bold;color:{_m_bg};white-space:nowrap;'
                        f'background:rgba(255,255,255,0.85);padding:0 3px;border-radius:3px;'
                        f'font-family:sans-serif;">{_feeder_lbl}</div>'
                        f'</div>'
                    )
                    _is_found = (_found_row is not None and
                                 str(row.get("Name", "")).lower() == str(_found_row.get("Name", "")).lower())
                    if _is_found:
                        _m_html = (
                            f'<div style="position:relative;width:60px;height:60px;display:flex;align-items:center;justify-content:center;">'
                            f'<div class="mh-found-ring" style="pointer-events:none;"></div>'
                            f'<div class="mh-found-ring mh-found-ring-delay" style="pointer-events:none;"></div>'
                            f'<div class="mh-circle" style="position:relative;z-index:1;width:26px;height:26px;border-radius:50%;'
                            f'background:{_m_bg};border:2px solid white;'
                            f'box-shadow:0 1px 4px rgba(0,0,0,0.4);'
                            f'display:flex;align-items:center;justify-content:center;'
                            f'font-weight:bold;font-size:13px;color:white;font-family:sans-serif;">'
                            f'{"★" if has_joint else "M"}</div>'
                            f'</div>'
                        )
                    folium.Marker(
                        location=[lat, lon],
                        popup=folium.Popup(popup_html, max_width=260),
                        tooltip=f"{row.get('Name','—')} | {'JOINT | ' if has_joint else ''}{status}",
                        z_index_offset=3000 if _is_found else _z,
                        icon=folium.DivIcon(
                            html=_m_html,
                            icon_size=(60, 60) if _is_found else (40, 44),
                            icon_anchor=(30, 30) if _is_found else (20, 13),
                        ),
                    ).add_to(marker_layer)

                _st_lc = {"Normal": "#27ae60", "Monitor": "#e67e22", "Abnormal": "#dc3545"}
                if feeder_coords:
                    _f_st = {}
                    for _fn2 in feeder_coords:
                        _fn2_df  = zone_lines_df[zone_lines_df["Feeder"]==_fn2] if "Feeder" in zone_lines_df.columns else pd.DataFrame()
                        _fn2_sts = _fn2_df["Status"].tolist() if "Status" in _fn2_df.columns else ["Normal"]
                        _f_st[_fn2] = ("Abnormal" if "Abnormal" in _fn2_sts else "Monitor" if "Monitor" in _fn2_sts else "Normal")
                    for _fname, _fcoords in feeder_coords.items():
                        _fph   = feeder_phase.get(_fname, "")
                        _lc    = _st_lc.get(_f_st.get(_fname, "Normal"), "#27ae60")
                        _off_m = _mh_ph_offsets.get(_fph, 0.0)
                        _fcoords_off = _mh_offset_coords(_fcoords, _off_m)
                        if len(_fcoords_off) > 1:
                            folium.PolyLine(
                                locations=_fcoords_off,
                                color=_lc,
                                weight=3,
                                opacity=0.85,
                                tooltip=f"{_fname} | Phase {_fph or '—'} | {zone} ({zone_status})",
                            ).add_to(m)
                            _mi = len(_fcoords_off) // 2
                            _ml = [
                                (_fcoords_off[_mi - 1][0] + _fcoords_off[_mi][0]) / 2,
                                (_fcoords_off[_mi - 1][1] + _fcoords_off[_mi][1]) / 2,
                            ] if _mi > 0 else _fcoords_off[0]
                            _ph_lbl = f"Ph.{_fph}" if _fph else _fname
                            folium.Marker(
                                location=_ml,
                                z_index_offset=4000,
                                icon=folium.DivIcon(
                                    html=(
                                        f'<div style="display:inline-block;font-size:9px;font-weight:bold;color:{_lc};'
                                        f'background:rgba(255,255,255,0.88);padding:1px 4px;'
                                        f'border-radius:3px;white-space:nowrap;'
                                        f'border:1px solid {_lc};font-family:sans-serif;'
                                        f'transform:translateX(-50%) rotate(90deg);transform-origin:center center;">'
                                        f'{_ph_lbl}</div>'
                                    ),
                                    icon_size=(1, 20),
                                    icon_anchor=(0, 10),
                                ),
                            ).add_to(m)

                if zone_coords and show_zone_labels:
                    c_lat = sum(c[0] for c in zone_coords) / len(zone_coords)
                    c_lon = sum(c[1] for c in zone_coords) / len(zone_coords)
                    _zc = zone_line_colors.get(zone, "#607d8b")
                    folium.Marker(
                        location=[c_lat, c_lon],
                        z_index_offset=5000,
                        icon=folium.DivIcon(
                            html=f'<div style="font-size:12px;font-weight:bold;color:white;'
                                 f'background:{_zc};padding:3px 10px;'
                                 f'border-radius:4px;white-space:nowrap;'
                                 f'box-shadow:0 1px 4px rgba(0,0,0,0.5);'
                                 f'z-index:1000;position:relative;">'
                                 f'{zone}</div>',
                            icon_size=(70, 24),
                            icon_anchor=(35, 12),
                            class_name="zone-label-icon",
                        ),
                    ).add_to(m)

            with _col_map:
                if _found_row is not None and _selected_name:
                    _feeder_found = str(_found_row.get("Feeder", "")).strip()
                    _feeder_label = f" | Feeder: {_feeder_found}" if _feeder_found else ""
                    st.success(f"📍 **{_found_row.get('Name','')}** — {_found_row.get('Zone', '')}{_feeder_label}")
                st_folium(m, width="100%", height=540, returned_objects=[])

        st.markdown("---")
        _pin_legend = (
            "<b>Manhole Pin (M) Color:</b> &nbsp;"
            "<span style='background:#27ae60;color:white;border-radius:50%;padding:1px 6px;font-weight:bold;font-size:12px;'>M</span> Normal &nbsp;&nbsp;"
            "<span style='background:#ff8c00;color:white;border-radius:50%;padding:1px 6px;font-weight:bold;font-size:12px;'>M</span> Monitor &nbsp;&nbsp;"
            "<span style='background:#dc3545;color:white;border-radius:50%;padding:1px 6px;font-weight:bold;font-size:12px;'>M</span> Abnormal &nbsp;&nbsp;"
            "| <b>Joint (★):</b> same color as condition"
        )
        _zone_swatches = "  ".join(
            f"<span style='display:inline-block;width:28px;height:5px;"
            f"background:{color};border-radius:2px;vertical-align:middle;margin-right:2px'></span>"
            f"<span style='font-size:12px'>{zname}</span>"
            for zname, color in zone_line_colors.items()
        )
        st.markdown(_pin_legend, unsafe_allow_html=True)
        st.markdown(f"<b>Cable Route Color (Zone):</b><br>{_zone_swatches}", unsafe_allow_html=True)

# ==========================================
# Page 2.1: Network Topology
# ==========================================
elif page == "Network Topology":
    import graphviz

    # Cross-page bridge: a click on a manhole box in the diagram (JS, below) writes
    # the manhole name into this hidden widget, which triggers this rerun. We hand
    # that name to the GPS Mapping page's own "find by name" search (same
    # session_state key it already reads) and then simulate a sidebar click to
    # navigate there — its existing center/zoom/highlight logic does the rest.
    # Read+consume BEFORE the widget below is (re)instantiated this run — Streamlit
    # forbids writing session_state for a key after its widget has rendered.
    _topo_clicked = st.session_state.get("topo_node_click", "")
    _topo_navigate = bool(_topo_clicked)
    if _topo_navigate:
        st.session_state["map_search_name"] = _topo_clicked
        st.session_state["topo_node_click"] = ""

    st.markdown(
        '<style>.st-key-topo_node_click_wrap{position:absolute;width:1px;height:1px;'
        'overflow:hidden;opacity:0;pointer-events:none;}</style>',
        unsafe_allow_html=True,
    )
    with st.container(key="topo_node_click_wrap"):
        st.text_input("", key="topo_node_click", label_visibility="collapsed")

    st.title("Cable Network Topology")
    st.caption("Single Line Diagram (SLD) — manholes grouped by feeder circuit, connected in cable-route sequence.")

    _pdf_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "CC-03_Edit.pdf"))
    if os.path.exists(_pdf_path):
        with open(_pdf_path, "rb") as _f:
            st.download_button("📄 View CC-03 Cable Circuit Drawing", _f.read(),
                               file_name="CC-03_Edit.pdf", mime="application/pdf",
                               type="primary")
    else:
        st.warning("CC-03_Edit.pdf not found.")
    st.markdown("---")

    db_ok_topo = db.is_connected()
    df_topo = db.get_manholes_df() if db_ok_topo else pd.DataFrame()
    _topo_issues = db.get_manhole_issues() if db_ok_topo else {}

    if df_topo.empty or "Name" not in df_topo.columns:
        st.info("No manhole data available to draw the diagram.")
    else:
        _status_colors = {"Normal": "#27ae60", "Monitor": "#f39c12", "Abnormal": "#e74c3c"}
        _HIGHLIGHT = "#f1c40f"

        # No dedicated sequence column exists in the DB. Manhole names follow
        # "MH-<zone>-<seq>" (e.g. MH-1-003), so the trailing number is used
        # as the cable-route order within each feeder.
        def _seq_num(name):
            m = re.search(r'(\d+)$', str(name))
            return int(m.group(1)) if m else 0

        df_topo["_feeder"] = (
            df_topo["Feeder"].astype(str).str.strip().replace("", "Unassigned")
            if "Feeder" in df_topo.columns else "Unassigned"
        )
        df_topo["_seq"] = df_topo["Name"].apply(_seq_num)

        # Searchable selectbox: type to filter, click a suggestion to jump to it.
        _search_opts = sorted(set(df_topo["_feeder"].unique()) | set(df_topo["Name"].unique()))
        search_term = st.selectbox(
            "🔍 Find manhole or feeder", options=[""] + _search_opts, index=0,
            key="topo_search", format_func=lambda v: v if v else "Type to search…",
        )

        dot = graphviz.Digraph()
        dot.attr(rankdir="LR")
        dot.attr("node", shape="box", style="filled", fillcolor="white",
                  fontname="Helvetica", fontsize="10")
        dot.attr("edge", color="#666666", arrowsize="0.7")

        _term_lower = search_term.lower()

        for feeder in sorted(df_topo["_feeder"].unique()):
            sub = df_topo[df_topo["_feeder"] == feeder].sort_values("_seq")
            cluster_id = "cluster_" + re.sub(r'\W+', '_', str(feeder))
            feeder_match = bool(_term_lower) and _term_lower in str(feeder).lower()
            with dot.subgraph(name=cluster_id) as c:
                cluster_attrs = {
                    "label": str(feeder), "style": "dashed", "color": "#888888",
                    "fontname": "Helvetica-Bold", "fontsize": "11",
                }
                if feeder_match:
                    cluster_attrs.update({"color": _HIGHLIGHT, "penwidth": "3",
                                           "class": "ug-highlight-cluster"})
                c.attr(**cluster_attrs)
                prev_id = None
                for _, mh_row in sub.iterrows():
                    # Node ID combines feeder + manhole name so the same manhole
                    # name on two different feeders never collides in the graph.
                    node_id = f"{feeder}_{mh_row['Name']}"
                    fill = _status_colors.get(str(mh_row.get("Status", "Normal")), "#ffffff")
                    _mh_name_s = str(mh_row["Name"])
                    _issues = [f"{lbl}: {st_}" for lbl, st_ in _topo_issues.get(_mh_name_s, [])
                               if lbl != "Overall Condition"]
                    _tooltip = (f"{_mh_name_s} — " + "; ".join(_issues)) if _issues else f"{_mh_name_s} — all parameters normal"
                    node_attrs = {
                        "label": _mh_name_s, "fillcolor": fill,
                        "fontcolor": "white" if fill != "#f39c12" else "black",
                        "tooltip": _tooltip,
                    }
                    if bool(_term_lower) and _term_lower in str(mh_row["Name"]).lower():
                        node_attrs.update({"color": _HIGHLIGHT, "penwidth": "4",
                                            "class": "ug-highlight"})
                    c.node(node_id, **node_attrs)
                    if prev_id is not None:
                        dot.edge(prev_id, node_id)
                    prev_id = node_id

        st.graphviz_chart(dot)
        st.caption(
            "Dashed box = feeder circuit • Green = Normal • Orange = Monitor • Red = Abnormal. "
            "Manhole order within a feeder is inferred from the trailing number in its name "
            "(e.g. MH-1-003) since no dedicated sequence column exists yet. "
            "Drag to pan, scroll to zoom, double-click to reset."
        )
        _stc.html(f"""<script>
(function(){{
  var SEARCH_TERM = {json.dumps(search_term)};
  function setup(){{
    var container = window.parent.document.querySelector('[data-testid="stGraphVizChart"]');
    if(!container){{ setTimeout(setup,300); return; }}
    var svg = container.querySelector('svg');
    if(!svg){{ setTimeout(setup,300); return; }}

    if(!window.parent._ugPanZoom){{
      window.parent._ugPanZoom = {{scale:1,panX:0,panY:0,isPanning:false,startX:0,startY:0,container:null,svg:null}};
      window.parent.document.addEventListener('mousemove', function(e){{
        var st = window.parent._ugPanZoom;
        if(!st.isPanning || !st.svg) return;
        st.panX = e.clientX - st.startX;
        st.panY = e.clientY - st.startY;
        st.svg.style.transformOrigin = "0 0";
        st.svg.style.transform = "translate("+st.panX+"px,"+st.panY+"px) scale("+st.scale+")";
      }});
      window.parent.document.addEventListener('mouseup', function(){{
        var st = window.parent._ugPanZoom;
        st.isPanning = false;
        if(st.container) st.container.style.cursor = "grab";
      }});
    }}
    var state = window.parent._ugPanZoom;
    // Streamlit/React may reuse the same SVG DOM node across reruns, so
    // svg !== previous svg is not a reliable "did the search change" signal
    // — track the search term itself instead.
    var searchChanged = (state.lastSearch !== SEARCH_TERM);
    state.container = container; state.svg = svg; state.lastSearch = SEARCH_TERM;

    // Click a manhole box -> write its name into the hidden bridge input so
    // Python can pick it up and hand off to the GPS Mapping page's search.
    // Re-attached unconditionally every run since stale handlers from a
    // previous render may no longer be attached to the current node elements.
    var nodeEls = svg.querySelectorAll("g.node");
    nodeEls.forEach(function(nodeEl){{
      nodeEl.style.cursor = "pointer";
      nodeEl.onclick = function(e){{
        e.stopPropagation();
        var textEl = nodeEl.querySelector("text");
        var manholeName = textEl ? textEl.textContent : "";
        if(!manholeName) return;
        var hiddenInput = window.parent.document.querySelector(".st-key-topo_node_click_wrap input");
        if(!hiddenInput) return;
        var setter = Object.getOwnPropertyDescriptor(window.parent.HTMLInputElement.prototype, "value").set;
        setter.call(hiddenInput, manholeName);
        hiddenInput.dispatchEvent(new Event("input", {{bubbles:true}}));
        hiddenInput.dispatchEvent(new Event("change", {{bubbles:true}}));
        hiddenInput.focus();
        hiddenInput.blur();
      }};
    }});

    container.style.overflow = "hidden";
    container.style.cursor = "grab";
    container.style.touchAction = "none";

    container.onwheel = function(e){{
      e.preventDefault();
      var rect = container.getBoundingClientRect();
      var mx = e.clientX - rect.left, my = e.clientY - rect.top;
      var delta = e.deltaY < 0 ? 1.1 : 0.9;
      var newScale = Math.min(8, Math.max(0.2, state.scale * delta));
      state.panX = mx - (mx - state.panX) * (newScale / state.scale);
      state.panY = my - (my - state.panY) * (newScale / state.scale);
      state.scale = newScale;
      svg.style.transform = "translate("+state.panX+"px,"+state.panY+"px) scale("+state.scale+")";
    }};
    container.onmousedown = function(e){{
      state.isPanning = true;
      state.startX = e.clientX - state.panX;
      state.startY = e.clientY - state.panY;
      container.style.cursor = "grabbing";
    }};
    container.ondblclick = function(){{
      state.scale = 1; state.panX = 0; state.panY = 0;
      svg.style.transform = "translate(0px,0px) scale(1)";
    }};

    if(!searchChanged) return;  // pan/zoom listeners refreshed; nothing else to do

    svg.style.transformOrigin = "0 0";

    // Locate highlighted node/cluster (server-side already tagged the match)
    // and fit it into view; otherwise reset to the default view.
    var targets = Array.prototype.slice.call(svg.querySelectorAll(".ug-highlight, .ug-highlight-cluster"));
    if(SEARCH_TERM && targets.length > 0){{
      // Graphviz nests nodes/clusters inside their own <g transform="..."> groups,
      // so getBBox() returns LOCAL coordinates, not document/viewBox coordinates.
      // Reset to identity first, then use getBoundingClientRect() (viewport pixels,
      // correct for all nested transforms) relative to the container instead.
      svg.style.transform = "translate(0px,0px) scale(1)";
      var cRect = container.getBoundingClientRect();
      var minX=Infinity, minY=Infinity, maxX=-Infinity, maxY=-Infinity;
      targets.forEach(function(t){{
        var r = t.getBoundingClientRect();
        minX = Math.min(minX, r.left - cRect.left); minY = Math.min(minY, r.top - cRect.top);
        maxX = Math.max(maxX, r.right - cRect.left); maxY = Math.max(maxY, r.bottom - cRect.top);
      }});
      var bw = Math.max(1, maxX - minX), bh = Math.max(1, maxY - minY);
      var cw = container.clientWidth, ch = container.clientHeight;
      var newScale = Math.min(4, Math.max(0.3, Math.min(cw / bw, ch / bh) * 0.8));
      var cx = minX + bw / 2, cy = minY + bh / 2;
      state.scale = newScale;
      state.panX = cw / 2 - cx * newScale;
      state.panY = ch / 2 - cy * newScale;
    }} else {{
      state.scale = 1; state.panX = 0; state.panY = 0;
    }}
    svg.style.transform = "translate("+state.panX+"px,"+state.panY+"px) scale("+state.scale+")";
  }}
  setup();
}})();
</script>""", height=0)

        if _topo_navigate:
            _goto("Manhole GPS Mapping")

# ==========================================
# Page 3: Health Index & Risk Assessment
# ==========================================
elif page == "Health Index & Risk Assessment":
    st.title("Asset Health Index & Risk Assessment")
    st.caption("Evaluate condition scores and map assets on the standard 5x5 Risk Matrix.")
    st.markdown("""<style>
    .hi-card-hdr{background:linear-gradient(135deg,#00b8eb,#0d8bbf);color:white;text-align:center;
      padding:7px 10px;font-size:13px;font-weight:700;letter-spacing:0.6px;border-radius:8px 8px 0 0;}
    .hi-card-body{border:1px solid #e3e8ee;border-top:none;border-radius:0 0 8px 8px;
      padding:12px 14px;background:white;font-family:sans-serif;margin-bottom:8px;}
    div[data-testid="stButton"] button{padding:5px 12px!important;font-size:12px!important;min-height:34px!important;}
    </style>""", unsafe_allow_html=True)
    _hi_left, _hi_right = st.columns([1.5, 1])
    with _hi_left:
        _lg, _lm = st.columns(2)
        with _lg:
            st.markdown('<div class="hi-card-hdr">⚙ OVERALL HEALTH INDEX</div>', unsafe_allow_html=True)
            _hi_gauge_slot = st.empty()
        with _lm:
            _hi_matrix_title_slot = st.empty()
            _hi_zone_slot = st.empty()
            _hi_matrix_table_slot = st.empty()
    with _hi_right:
        st.markdown('<div class="hi-card-hdr">📊 COMPONENT HEALTH BREAKDOWN</div>', unsafe_allow_html=True)
        _hi_breakdown_slot = st.empty()
        st.markdown('<div class="hi-card-hdr">🔧 MAINTENANCE PRIORITY (highest first)</div>', unsafe_allow_html=True)
        _hi_priority_slot = st.empty()
    st.markdown("---")

    db_ok = db.is_connected()

    STANDARD_WEIGHTS = [16.67, 16.67, 16.67, 16.67, 16.67, 16.65]
    EXPERT_WEIGHTS   = [15.0,  20.0,  25.0,  20.0,  12.0,   8.0]

    if "hi_weights" not in st.session_state:
        st.session_state.hi_weights = STANDARD_WEIGHTS.copy()
    if "hi_weight_mode" not in st.session_state:
        st.session_state.hi_weight_mode = "Standard"

    health_items = [
        "Health Index based on Aging",
        "Feeder Health Index",
        "Cable Health Index",
        "Joint Health Index",
        "Manhole Health Index",
        "Spare Part Availability Index",
    ]

    _zone_name_opts = zone_data.get_zone_names() if hasattr(zone_data, 'get_zone_names') else [f"Zone {i}" for i in range(1, 10)]
    zone_hi = st.session_state.get("hi_zone_filter", _zone_name_opts[0])

    if zone_hi != st.session_state.get("_hi_prev_zone") and db_ok:
        st.session_state["_hi_prev_zone"] = zone_hi
        _auto_result = db.calculate_health_scores(zone_hi if zone_hi != "All Zones" else None)
        if _auto_result:
            st.session_state.pop("health_index_editor", None)
            st.session_state["_hi_scores"] = _auto_result["scores"]
            st.session_state["_hi_like"]   = _auto_result["likelihood"]
            st.session_state["_hi_cons"]   = _auto_result["consequence"]
            st.session_state["_hi_rem"]    = _auto_result["remarks"]

    @st.dialog("Configure Weights")
    def _weight_dialog(mode_name, preset_weights):
        st.caption(f"Preset: **{mode_name}** — edit values then click Apply.")
        new_weights = []
        for i, (item, w) in enumerate(zip(health_items, preset_weights)):
            val = st.number_input(
                item, min_value=0.0, max_value=100.0,
                value=float(w), step=0.5, format="%.2f",
                key=f"_wd_{i}",
            )
            new_weights.append(val)
        _tot = sum(new_weights)
        if abs(_tot - 100) > 0.5:
            st.error(f"Total: {_tot:.2f}%  — must equal 100%")
        else:
            st.success(f"Total: {_tot:.2f}% ✓")
        _a, _c = st.columns(2)
        with _a:
            if st.button("Apply", type="primary", use_container_width=True, disabled=abs(_tot-100)>0.5):
                st.session_state.hi_weights = new_weights
                st.session_state.hi_weight_mode = mode_name
                st.session_state.pop("health_index_editor", None)
                st.rerun()
        with _c:
            if st.button("Cancel", use_container_width=True):
                st.rerun()

    st.markdown('<div style="font-size:14px;font-weight:700;color:#0d8bbf;margin:6px 0 2px;">⚖ Weight Configuration</div>', unsafe_allow_html=True)
    _wmode = st.session_state.get("hi_weight_mode", "Standard")
    col_wb1, col_wb2, col_wb3 = st.columns([1.3, 1.3, 3.4])
    with col_wb1:
        _std_label = "✅ Standard Weights" if _wmode == "Standard" else "Standard Weights"
        if st.button(_std_label, use_container_width=True,
                     type="primary" if _wmode == "Standard" else "secondary"):
            _weight_dialog("Standard", STANDARD_WEIGHTS.copy())
    with col_wb2:
        _exp_label = "✅ Expert Weights" if _wmode == "Expert" else "Expert Weights"
        if st.button(_exp_label, use_container_width=True,
                     type="primary" if _wmode == "Expert" else "secondary"):
            _weight_dialog("Expert", EXPERT_WEIGHTS.copy())
    with col_wb3:
        weight_total = sum(st.session_state.hi_weights)
        if abs(weight_total - 100) > 0.5:
            st.error(f"Weights must sum to 100% (current: {weight_total:.1f}%)")

    col_hi_left = st.container()

    with col_hi_left:
        st.markdown('<div style="font-size:14px;font-weight:700;color:#0d8bbf;margin:8px 0 2px;">📋 Component Scores '
                    '<span style="font-weight:400;font-size:11px;color:#999;">— auto-calculated from inspection data; edit to override</span></div>',
                    unsafe_allow_html=True)

        _default_scores = [72.0, 75.0, 68.0, 52.0, 70.0, 65.0]
        _default_likelihood = [2, 2, 3, 3, 2, 2]
        _default_consequence = [3, 4, 4, 5, 3, 2]
        _default_remarks = [
            "Cable age 10–17 yrs; ~33–57% design life consumed",
            "2/25 manholes Abnormal; feeder route mostly Normal",
            "Jacket Monitor at SB-I6-1A & SB-I6-4; Abnormal at SB-I2-1/2",
            "4 of 6 joint bays Monitor/Abnormal — priority inspection needed",
            "Moisture Monitor at COCO3; current imbalance at SB-I6-8",
            "Critical spare inventory partially available",
        ]

        if "_hi_scores" not in st.session_state and db_ok:
            latest = db.get_latest_health_scores(zone_hi if zone_hi != "All Zones" else None)
            if latest:
                st.session_state["_hi_scores"] = latest["scores"]
                st.session_state["_hi_like"]   = latest["likelihood"]
                st.session_state["_hi_cons"]   = latest["consequence"]
                st.session_state["_hi_rem"]    = latest["remarks"]
                st.session_state["_hi_loaded_date"] = latest.get("assessed_date", "")

        col_calc, _ = st.columns([1.4, 4.6])
        with col_calc:
            if st.button("🔄 Calculate from DB", key="hi_calc_btn", type="primary", use_container_width=True):
                db.update_manhole_health_scores()  # refresh per-manhole score (drives Overview gauge)
                result = db.calculate_health_scores(zone_hi if zone_hi != "All Zones" else None)
                if result:
                    db.save_health_scores(result, zone_hi if zone_hi != "All Zones" else None)
                    st.session_state.pop("health_index_editor", None)
                    st.session_state["_hi_scores"] = result["scores"]
                    st.session_state["_hi_like"]   = result["likelihood"]
                    st.session_state["_hi_cons"]   = result["consequence"]
                    st.session_state["_hi_rem"]    = result["remarks"]
                    st.session_state["_hi_calc_info"] = f"Calculated from {result['total']} inspection records."
                    st.session_state.pop("_hi_loaded_date", None)
                    st.rerun()
                else:
                    st.error("No inspection data found in DB.")

        if "_hi_calc_info" in st.session_state:
            st.success(st.session_state.pop("_hi_calc_info"))
        if "_hi_loaded_date" in st.session_state and st.session_state["_hi_loaded_date"]:
            st.caption(f"Showing saved assessment from {st.session_state['_hi_loaded_date']}")

        scores   = st.session_state.get("_hi_scores", [0.0] * 6)
        likehood = st.session_state.get("_hi_like",   [1] * 6)
        conseq   = st.session_state.get("_hi_cons",   [1] * 6)
        remarks  = st.session_state.get("_hi_rem",    [""] * 6)

        initial_health_data = {
            "Asset Parameters / Sub-Items": health_items,
            "Condition Score (%)": scores,
            "Weight (%)": st.session_state.hi_weights,
            "Likelihood (1-5)": likehood,
            "Consequence (1-5)": conseq,
            "Remarks": remarks,
        }

        df_hi = pd.DataFrame(initial_health_data)

        st.markdown("""<style>
        [data-testid="stDataEditor"] [role="gridcell"] > div,
        [data-testid="stDataEditor"] [role="gridcell"] input,
        [data-testid="stDataEditor"] [role="columnheader"] > div {
            text-align: center !important;
            justify-content: center !important;
        }
        </style>""", unsafe_allow_html=True)
        
        _hi_label_col, _hi_editor_col = st.columns([2, 5])
        with _hi_label_col:
            _label_html = (
                '<div style="font-family:sans-serif;font-size:14px;">'
                '<div style="height:38px;font-weight:600;border-bottom:2px solid #e0e0e0;'
                'display:flex;align-items:flex-end;padding-bottom:6px;">Asset Parameters / Sub-Items</div>'
            )
            for item in health_items:
                _label_html += (
                    f'<div style="height:35px;display:flex;align-items:center;'
                    f'border-bottom:1px solid #f0f0f0;padding:0 4px;">{item}</div>'
                )
            _label_html += '</div>'
            st.markdown(_label_html, unsafe_allow_html=True)

        with _hi_editor_col:
            _edited_cols = st.data_editor(
                df_hi[["Condition Score (%)", "Weight (%)", "Likelihood (1-5)", "Consequence (1-5)", "Remarks"]],
                column_config={
                    "Condition Score (%)": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, format="%.1f%%"),
                    "Weight (%)": st.column_config.NumberColumn(min_value=0.0, max_value=100.0, format="%.2f%%"),
                    "Likelihood (1-5)": st.column_config.SelectboxColumn(options=[1, 2, 3, 4, 5]),
                    "Consequence (1-5)": st.column_config.SelectboxColumn(options=[1, 2, 3, 4, 5]),
                    "Remarks": st.column_config.TextColumn(width="medium"),
                },
                hide_index=True,
                use_container_width=True,
                key="health_index_editor",
            )

        edited_hi_df = _edited_cols.copy()
        edited_hi_df.insert(0, "Asset Parameters / Sub-Items", health_items)

        st.session_state.hi_weights = edited_hi_df["Weight (%)"].tolist()

        if not edited_hi_df.empty:
            st.markdown("---")
            total_w = edited_hi_df["Weight (%)"].sum()
            if abs(total_w - 100) <= 0.5:
                # Headline Health Index = the SAME engine condition index shown on
                # the Overview gauge: the average of each manhole's documented
                # sub-factor formula (db._hi_from_row, README §5). This keeps the two
                # pages consistent. The component table below stays as the risk /
                # diagnostic breakdown (and still carries Aging & Spare-parts).
                _route_df = (db.get_manholes_df(zone_hi if zone_hi != "All Zones" else None)
                             if db_ok else pd.DataFrame())
                if not _route_df.empty and "Health Score" in _route_df.columns:
                    _route_hi = pd.to_numeric(_route_df["Health Score"], errors="coerce").dropna().mean()
                    _route_hi = float(_route_hi) if pd.notna(_route_hi) else 0.0
                else:
                    # No live manhole rows — fall back to the component-weighted value.
                    _route_hi = (edited_hi_df["Condition Score (%)"] * edited_hi_df["Weight (%)"] / 100).sum()
                _hi_val = round(_route_hi, 1)
                _hi_color = (
                    "#2ecc71" if _hi_val >= 80 else
                    "#f39c12" if _hi_val >= 60 else
                    "#e67e22" if _hi_val >= 40 else
                    "#e74c3c"
                )
                _hi_label = (
                    "Good" if _hi_val >= 80 else
                    "Monitor" if _hi_val >= 60 else
                    "Caution" if _hi_val >= 40 else
                    "Critical"
                )
                
                # Per-zone bars use the same engine condition index as the headline
                # (mean of stored per-manhole health_score), so they match Overview.
                _zone_scores = {}
                if db_ok:
                    for _zn in [f"Zone {i}" for i in range(1, 10)]:
                        try:
                            _zdf = db.get_manholes_df(_zn)
                            if not _zdf.empty and "Health Score" in _zdf.columns:
                                _zv = pd.to_numeric(_zdf["Health Score"], errors="coerce").dropna().mean()
                                if pd.notna(_zv):
                                    _zone_scores[_zn] = round(float(_zv), 1)
                        except Exception:
                            pass

                def _bar_html(val, height="12px"):
                    c = ("#2ecc71" if val >= 80 else "#f39c12" if val >= 60
                         else "#e67e22" if val >= 40 else "#e74c3c")
                    return (
                        f'<div style="position:relative;background:#e0e0e0;border-radius:6px;'
                        f'height:{height};overflow:hidden;">'
                        f'<div style="width:{val}%;height:100%;border-radius:6px;'
                        f'background:linear-gradient(90deg,{c}cc,{c});"></div></div>'
                    )

                _all_zones = [f"Zone {i}" for i in range(1, 10)]
                _zone_cells = ""
                for _zn in _all_zones:
                    _zv = _zone_scores.get(_zn)
                    _zc = ("#2ecc71" if _zv is not None and _zv >= 80 else
                           "#f39c12" if _zv is not None and _zv >= 60 else
                           "#e67e22" if _zv is not None and _zv >= 40 else
                           "#e74c3c" if _zv is not None else "#bdc3c7")
                    _zval_txt = f"{_zv:.1f}%" if _zv is not None else "N/A"
                    _zbar = _bar_html(_zv if _zv is not None else 0)
                    _zone_cells += (
                        f'<div style="padding:4px 0;">'
                        f'<div style="display:flex;justify-content:space-between;'
                        f'font-size:11px;margin-bottom:2px;">'
                        f'<span style="font-weight:600;color:#444;">{_zn}</span>'
                        f'<span style="font-weight:bold;color:{_zc};">{_zval_txt}</span></div>'
                        f'{_zbar}</div>'
                    )

                _gauge_html = f"""
                    <div class="hi-card-body">
                      <div style="font-size:15px;font-weight:bold;margin-bottom:2px;color:#0d8bbf;">
                        Route Health Index (condition)
                      </div>
                      <div style="font-size:10px;color:#999;margin-bottom:6px;">
                        Same formula as the Overview gauge · avg of per-manhole sub-factors
                      </div>
                      <div style="display:flex;align-items:center;gap:10px;">
                        <div style="font-size:28px;font-weight:bold;color:{_hi_color};min-width:72px;">
                          {_hi_val:.1f}%
                        </div>
                        <span style="background:{_hi_color};color:white;font-size:11px;
                          font-weight:bold;padding:2px 10px;border-radius:12px;">
                          {_hi_label}
                        </span>
                      </div>
                      <div style="position:relative;background:#e0e0e0;border-radius:8px;
                                  height:18px;margin-top:10px;overflow:hidden;">
                        <div style="width:{_hi_val}%;height:100%;border-radius:8px;
                          background:linear-gradient(90deg,{_hi_color}cc,{_hi_color});"></div>
                        <div style="position:absolute;top:0;left:0;width:100%;height:100%;
                          display:flex;align-items:center;justify-content:flex-end;
                          padding-right:8px;font-size:11px;font-weight:bold;color:#555;">
                          100%
                        </div>
                      </div>
                      <div style="display:flex;justify-content:space-between;
                                  font-size:10px;color:#999;margin-top:3px;">
                        <span>0</span><span>25</span><span>50</span><span>75</span><span>100</span>
                      </div>
                      <div style="margin-top:14px;border-top:1px solid #e8e8e8;padding-top:10px;">
                        <div style="font-size:12px;font-weight:600;color:#555;margin-bottom:6px;">
                          Per Zone
                        </div>
                        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:4px 16px;">
                          {_zone_cells}
                        </div>
                      </div>
                    </div>"""
                _hi_gauge_slot.markdown(_gauge_html, unsafe_allow_html=True)

                # ── Component Health Breakdown (read-friendly) → top-right slot ──
                _bd_html = '<div class="hi-card-body" style="font-size:12px;">'
                for _i, _it in enumerate(health_items):
                    _sc = float(edited_hi_df["Condition Score (%)"].iloc[_i])
                    _bc = ("#2ecc71" if _sc >= 85 else "#27ae60" if _sc >= 70 else
                           "#f39c12" if _sc >= 50 else "#e67e22" if _sc >= 30 else "#e74c3c")
                    _bnd = ("Very Good" if _sc >= 85 else "Good" if _sc >= 70 else
                            "Fair" if _sc >= 50 else "Poor" if _sc >= 30 else "Very Poor")
                    _bd_html += (
                        f'<div style="margin-bottom:6px;">'
                        f'<div style="display:flex;justify-content:space-between;font-size:11px;margin-bottom:2px;">'
                        f'<span style="color:#333;">{_it}</span>'
                        f'<span style="font-weight:bold;color:{_bc};white-space:nowrap;">{_sc:.0f}% · {_bnd}</span></div>'
                        f'<div style="background:#eee;border-radius:5px;height:11px;overflow:hidden;">'
                        f'<div style="width:{_sc}%;height:100%;background:{_bc};"></div></div>'
                        f'</div>'
                    )
                _bd_html += '</div>'
                _hi_breakdown_slot.markdown(_bd_html, unsafe_allow_html=True)
            else:
                st.error(f"Cannot compute Weighted HI — weights sum to {total_w:.1f}%, must equal 100%.")

            # ── Criteria Reference expander ───────────────────────────────
            with st.expander("Criteria Reference (active thresholds & sources)"):
                import sys as _sys, os as _os
                _sys.path.insert(0, _os.path.join(_os.path.dirname(__file__), "analysis"))
                import criteria as _crit
                for _param, _byclass in _crit.CRITERIA.items():
                    for _vc, _spec in _byclass.items():
                        _bands = ", ".join(f"{_v}->{_s}" for _v, _s in _spec["anchors"])
                        st.caption(f"**{_param}** ({_vc}): {_bands}  \n_Source: {_spec['source']}_")
                st.caption("PD pattern factor: none x1.0, corona x0.9, surface x0.7, internal x0.4")

            # ── Maintenance priority ranking ──────────────────────────────
            try:
                import sys as _sys2, os as _os2
                _sys2.path.insert(0, _os2.path.join(_os2.path.dirname(__file__), "analysis"))
                import health_index as _hix
                _LABELS = health_items
                _SCORES = edited_hi_df["Condition Score (%)"].tolist()
                _CONS   = edited_hi_df["Consequence (1-5)"].tolist()
                if len(_LABELS) == len(_SCORES) == len(_CONS) >= 1:
                    _prios = [_hix.priority(_s, _c) for _s, _c in zip(_SCORES, _CONS)]
                    _order = sorted(range(len(_SCORES)), key=lambda k: _prios[k], reverse=True)
                    _maxp = max(_prios) or 1
                    _pr_html = '<div class="hi-card-body" style="font-size:12px;">'
                    for _rank, _k in enumerate(_order, 1):
                        _p = _prios[_k]
                        _pc = ("#e74c3c" if _p >= _maxp * 0.66 else
                               "#e67e22" if _p >= _maxp * 0.33 else "#2ecc71")
                        _pr_html += (
                            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:5px;">'
                            f'<div style="width:20px;height:20px;border-radius:50%;background:{_pc};color:white;'
                            f'display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:11px;flex-shrink:0;">{_rank}</div>'
                            f'<div style="flex:1;font-size:11px;color:#333;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_LABELS[_k]}</div>'
                            f'<div style="width:40px;background:#eee;border-radius:5px;height:10px;overflow:hidden;flex-shrink:0;">'
                            f'<div style="width:{(_p / _maxp * 100):.0f}%;height:100%;background:{_pc};"></div></div>'
                            f'<div style="width:30px;text-align:right;font-weight:bold;color:{_pc};font-size:11px;flex-shrink:0;">{_p:.0f}</div>'
                            f'</div>'
                        )
                    _pr_html += ('<div style="font-size:9px;color:#999;margin-top:4px;">'
                                 'Priority = (100 − health) × consequence</div></div>')
                    _hi_priority_slot.markdown(_pr_html, unsafe_allow_html=True)
            except Exception:
                pass

    matrix_colors = {
        5: ["Medium", "High",   "High",     "Critical", "Critical"],
        4: ["Medium", "Medium", "High",     "High",     "Critical"],
        3: ["Low",    "Medium", "Medium",   "High",     "High"],
        2: ["Low",    "Low",    "Medium",   "Medium",   "High"],
        1: ["Low",    "Low",    "Low",      "Medium",   "Medium"],
    }
    colors      = {"Low": "#2ea44f", "Medium": "#ffc107", "High": "#fd7e14", "Critical": "#dc3545"}
    text_colors = {"Low": "white",   "Medium": "black",   "High": "white",   "Critical": "white"}

    # Dot color by condition band (matches the Health Index colour language).
    def _hi_dot_color(hi):
        return ("#2ea44f" if hi >= 70 else "#ffc107" if hi >= 50
                else "#fd7e14" if hi >= 30 else "#dc3545")

    cells_content = {r: {c: [] for c in range(1, 6)} for r in range(5, 0, -1)}

    # Each dot is a MANHOLE, placed by likelihood (from its condition Health
    # Index — same formula as the headline) x consequence (its criticality).
    # This keeps the matrix consistent with the Health Index.
    _risk_pts = db.get_manhole_risk_points(zone_hi if zone_hi != "All Zones" else None) if db_ok else []
    for _p in _risk_pts:
        l_val = _p["likelihood"]
        c_val = _p["consequence"]
        if 1 <= l_val <= 5 and 1 <= c_val <= 5:
            cells_content[l_val][c_val].append(_p)

    # Static fixed SVG matrix (same style as the Overview tab) — one dot per component
    _cw, _ch, _ox, _oy = 56, 46, 28, 18
    _sw = _ox + 5 * _cw + 4
    _sh = _oy + 5 * _ch + 20
    _svg = [f'<svg width="100%" viewBox="0 0 {_sw} {_sh}" preserveAspectRatio="xMidYMin meet" '
            f'style="max-width:{_sw}px;display:block;margin:auto;" xmlns="http://www.w3.org/2000/svg">']
    for r in range(5, 0, -1):
        for c in range(1, 6):
            x = _ox + (c - 1) * _cw
            y = _oy + (5 - r) * _ch
            lvl = matrix_colors[r][c - 1]
            _svg.append(f'<rect x="{x}" y="{y}" width="{_cw}" height="{_ch}" fill="{colors[lvl]}" '
                        f'stroke="white" stroke-width="2"><title>L:{r} C:{c} — {lvl}</title></rect>')
            if not cells_content[r][c]:
                _svg.append(f'<text x="{x + _cw // 2}" y="{y + _ch // 2 + 4}" text-anchor="middle" '
                            f'font-size="12" font-weight="700" fill="white" opacity="0.4">{lvl[0]}</text>')
    for r in range(5, 0, -1):
        _ly = _oy + (5 - r) * _ch + _ch // 2 + 4
        _svg.append(f'<text x="{_ox - 5}" y="{_ly}" text-anchor="end" font-size="11" font-weight="700" fill="#555">{r}</text>')
    for c in range(1, 6):
        _cx = _ox + (c - 1) * _cw + _cw // 2
        _svg.append(f'<text x="{_cx}" y="{_oy - 4}" text-anchor="middle" font-size="11" font-weight="700" fill="#555">{c}</text>')
    _svg.append(f'<text x="{_ox + 5 * _cw // 2}" y="{_sh - 2}" text-anchor="middle" font-size="10" font-weight="700" fill="#555">Consequence →</text>')
    _svg.append(f'<text x="10" y="{_oy + 5 * _ch // 2}" text-anchor="middle" font-size="10" font-weight="700" fill="#555" transform="rotate(-90,10,{_oy + 5 * _ch // 2})">Likelihood</text>')
    for r in range(5, 0, -1):
        for c in range(1, 6):
            _items = cells_content[r][c]
            if not _items:
                continue
            _cx = _ox + (c - 1) * _cw + _cw // 2
            _cy = _oy + (5 - r) * _ch + _ch // 2
            x = _ox + (c - 1) * _cw
            y = _oy + (5 - r) * _ch
            if len(_items) == 1:
                _dc = _hi_dot_color(_items[0]["hi"])
                _svg.append(f'<circle cx="{_cx}" cy="{_cy}" r="8" fill="{_dc}" stroke="white" stroke-width="2"/>')
            else:
                _svg.append(f'<circle cx="{_cx}" cy="{_cy}" r="11" fill="#37474f" stroke="white" stroke-width="2"/>')
                _svg.append(f'<text x="{_cx}" y="{_cy + 4}" text-anchor="middle" font-size="11" font-weight="700" fill="white">{len(_items)}</text>')
            # Transparent overlay makes the whole cell clickable (opens the popup).
            _svg.append(f'<rect class="cellbtn" data-k="{r}-{c}" x="{x}" y="{y}" width="{_cw}" height="{_ch}" '
                        f'fill="transparent" style="cursor:pointer"><title>Click for {len(_items)} manhole(s)</title></rect>')
    _svg.append('</svg>')
    _svg_html = "".join(_svg)

    # Cell -> manholes payload for the click-to-open popup.
    _cell_data = {}
    for r in range(5, 0, -1):
        for c in range(1, 6):
            _items = cells_content[r][c]
            if not _items:
                continue
            _cell_data[f"{r}-{c}"] = {
                "L": r, "C": c, "level": matrix_colors[r][c - 1],
                "items": [{"name": _p["name"], "hi": _p["hi"], "band": _p["band"],
                           "zone": _p["zone"] or "—", "feeder": _p["feeder"],
                           "vc": _p["voltage_class"], "status": _p["status"],
                           "last": _p["last_inspected"]} for _p in _items],
            }
    _n_pts = len(_risk_pts)

    _legend = (
        f'<div class="rm-cap">Each dot = a manhole · {_n_pts} shown · '
        f'<b>click a cell for full details</b></div>'
        '<div class="rm-sub">Placed by <b>likelihood</b> (condition Health Index) × '
        '<b>consequence</b> (asset criticality). Numbered dot = manholes in that cell.</div>'
        '<div class="rm-leg">')
    for _lbl, _col in [("Good ≥70", "#2ea44f"), ("Fair 50–69", "#ffc107"),
                       ("Poor 30–49", "#fd7e14"), ("Critical <30", "#dc3545")]:
        _legend += f'<span><i style="background:{_col}"></i>{_lbl}</span>'
    _legend += '</div>'

    _rm_html = (
        '<!doctype html><html><head><meta charset="utf-8"><style>'
        '*{box-sizing:border-box;}body{margin:0;font-family:sans-serif;color:#333;}'
        '.rm-cap{font-size:11px;font-weight:bold;margin:8px 2px 4px;}'
        '.rm-sub{font-size:10px;color:#555;margin:0 2px 6px;}'
        '.rm-leg{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:10px;color:#444;}'
        '.rm-leg span{display:flex;align-items:center;gap:4px;}'
        '.rm-leg i{width:11px;height:11px;border-radius:50%;display:inline-block;border:1px solid #ccc;}'
        '.cellbtn:hover{fill:rgba(255,255,255,0.28);}'
        '.mhx-modal{display:none;position:fixed;inset:0;z-index:9999;align-items:center;justify-content:center;}'
        '.mhx-bg{position:absolute;inset:0;background:rgba(0,0,0,.5);}'
        '.mhx-box{position:relative;background:#fff;border-radius:10px;width:min(440px,94vw);'
        'max-height:90vh;overflow:auto;box-shadow:0 12px 40px rgba(0,0,0,.35);}'
        '.mhx-hd{position:sticky;top:0;background:#0d8bbf;color:#fff;padding:10px 14px;'
        'display:flex;justify-content:space-between;align-items:flex-start;gap:10px;}'
        '.mhx-x{cursor:pointer;font-size:20px;line-height:1;flex-shrink:0;}'
        '.mhx-bd{padding:6px 14px 12px;}'
        '.mhx-row{padding:12px 0;border-bottom:1px solid #eee;}'
        '.mhx-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:5px;}'
        '.mhx-nm{font-weight:800;font-size:15px;color:#1b2a3a;}'
        '.mhx-badge{display:inline-block;padding:2px 11px;border-radius:12px;font-size:11px;font-weight:700;color:#fff;}'
        '.mhx-health{display:flex;align-items:center;gap:7px;font-size:13px;font-weight:700;margin-bottom:5px;}'
        '.mhx-dot{width:11px;height:11px;border-radius:50%;display:inline-block;flex-shrink:0;}'
        '.mhx-meta{font-size:12px;}'
        '.mhx-meta .mrow{display:flex;flex-wrap:wrap;gap:3px 16px;margin-top:3px;}'
        '.mhx-meta .k{color:#9aa7b4;}.mhx-meta .v{color:#1b2a3a;font-weight:700;}'
        '</style></head><body>'
        + _svg_html + _legend +
        '<div id="mhx" class="mhx-modal"><div class="mhx-bg" onclick="cl()"></div>'
        '<div class="mhx-box"><div class="mhx-hd"><span id="mhx-t"></span>'
        '<span class="mhx-x" onclick="cl()">&times;</span></div>'
        '<div id="mhx-b" class="mhx-bd"></div></div></div>'
        '<script>'
        'var DATA=' + json.dumps(_cell_data) + ';'
        "function bc(h){return h>=70?'#2ea44f':h>=50?'#d39e00':h>=30?'#fd7e14':'#dc3545';}"
        "function sc(s){return s==='Abnormal'?'#dc3545':s==='Monitor'?'#f39c12':'#2ea44f';}"
        "function lt(l){return ['','very unlikely to fail','unlikely to fail','possible failure','likely to fail','very likely to fail'][l]+' ('+l+'/5)';}"
        "function ct(c){return ['','minimal impact','minor impact','moderate impact','major impact','severe impact'][c]+' ('+c+'/5)';}"
        "function vt(v){return v==='HV'?'High Voltage':v==='MV'?'Medium Voltage':v;}"
        'function op(k){var d=DATA[k];if(!d)return;'
        "var nn=d.items.length;"
        "document.getElementById('mhx-t').innerHTML="
        "'<div style=\\'font-size:14px;font-weight:800;\\'>'+nn+' '+(nn===1?'manhole':'manholes')+' here</div>'"
        "+'<div style=\\'font-size:11px;font-weight:400;margin-top:3px;opacity:.93;\\'>'+d.level+' risk \\u00b7 '+lt(d.L)+' \\u00b7 '+ct(d.C)+'</div>';"
        "document.getElementById('mhx-b').innerHTML=d.items.map(function(m){"
        "var zn=(m.zone||'\\u2014').replace(/^Zone\\s+/i,'');"
        "function p(k,v){return '<span><span class=\\'k\\'>'+k+' : </span><span class=\\'v\\'>'+(v||'\\u2014')+'</span></span>';}"
        "return '<div class=\\'mhx-row\\'>'"
        "+'<div class=\\'mhx-top\\'><span class=\\'mhx-nm\\'>'+m.name+'</span>'"
        "+'<span class=\\'mhx-badge\\' style=\\'background:'+sc(m.status)+'\\'>'+m.status+'</span></div>'"
        "+'<div class=\\'mhx-health\\' style=\\'color:'+bc(m.hi)+'\\'><span class=\\'mhx-dot\\' style=\\'background:'+bc(m.hi)+'\\'></span>Health '+m.hi+'% \\u2014 '+m.band+'</div>'"
        "+'<div class=\\'mhx-meta\\'><div class=\\'mrow\\'>'+p('Zone',zn)+p('Feeder',m.feeder)+p('Voltage',m.vc)+'</div>'"
        "+'<div class=\\'mrow\\'>'+p('Inspected',m.last)+'</div></div></div>';}).join('');"
        "document.getElementById('mhx').style.display='flex';}"
        "function cl(){document.getElementById('mhx').style.display='none';}"
        "document.querySelectorAll('.cellbtn').forEach(function(el){el.addEventListener('click',function(){op(el.getAttribute('data-k'));});});"
        '</script></body></html>'
    )

    _hi_matrix_title_slot.markdown('<div class="hi-card-hdr">⚠ RISK MATRIX (5×5)</div>', unsafe_allow_html=True)
    _hi_zone_slot.selectbox("Filter by Zone:", _zone_name_opts, key="hi_zone_filter")
    with _hi_matrix_table_slot:
        _stc.html(_rm_html, height=470, scrolling=True)

    # ── Predicted Remaining Life (forward-looking degradation forecast) ───────
    st.markdown("---")
    st.markdown('<div class="hi-card-hdr">⏳ PREDICTED REMAINING LIFE</div>', unsafe_allow_html=True)
    st.caption("Linear extrapolation of each manhole's Health Index trend across its inspection "
               "history, projected to the end-of-life threshold (HI = 30). Needs ≥ 2 inspection "
               "dates per manhole.")
    if not db_ok:
        st.info("Connect a database with multi-date inspection history to enable life prediction.")
    else:
        try:
            _pred = db.predict_remaining_life(zone_hi if zone_hi != "All Zones" else None)
        except Exception:
            _pred = []
        _forecastable = [p for p in _pred if p.get("remaining_years") is not None]
        if not _pred:
            st.info("No inspection records found for the selected zone.")
        elif not _forecastable and all(p["n_inspections"] < 2 for p in _pred):
            st.info("Each manhole has only one inspection — at least two dates are required "
                    "to estimate a degradation trend. Add a follow-up inspection to forecast.")
        else:
            _pl_rows = []
            for p in _pred:
                _ry = p["remaining_years"]
                if _ry is None:
                    _eol = "—"
                else:
                    _eol = f"{datetime.now().year + int(_ry)}"
                _conf = p.get("confidence", "None")
                _r2 = p.get("r_squared")
                _conf_disp = "—" if _conf == "None" else _conf
                if _r2 is not None and _conf != "None":
                    _conf_disp += f" (R²={_r2:.2f}, n={p['n_inspections']})"
                _pl_rows.append({
                    "Manhole": p["manhole"],
                    "Zone": p.get("zone") or "—",
                    "Current HI": p["current_hi"],
                    "Decline (HI/yr)": p["rate_per_year"] if p["rate_per_year"] is not None else "—",
                    "Remaining (yrs)": _ry if _ry is not None else "—",
                    "Est. EOL year": _eol,
                    "Outlook": p["label"],
                    "Confidence": _conf_disp,
                })
            _pl_df = pd.DataFrame(_pl_rows)

            def _outlook_color(val):
                c = {"Past end of life": "#dc3545", "Critical (< 1 yr)": "#dc3545",
                     "Monitor (1-3 yr)": "#fd7e14", "Healthy (> 3 yr)": "#2ea44f",
                     "Stable / improving": "#2ea44f"}.get(val, "#6c757d")
                return f"color:white;background-color:{c};font-weight:600;"

            def _conf_color(val):
                key = str(val).split(" ")[0]
                c = {"High": "#2ea44f", "Medium": "#fd7e14",
                     "Low": "#dc3545"}.get(key, "#6c757d")
                return f"color:{c};font-weight:600;"

            try:
                _styled = (_pl_df.style
                           .applymap(_outlook_color, subset=["Outlook"])
                           .applymap(_conf_color, subset=["Confidence"]))
                st.dataframe(_styled, use_container_width=True, hide_index=True)
            except Exception:
                st.dataframe(_pl_df, use_container_width=True, hide_index=True)
            st.caption("Confidence reflects how many inspections support the trend and how well a "
                       "straight line fits them (R²). Two-point trends are capped at Low — treat "
                       "their year estimates as directional, not precise.")
            if _forecastable:
                _soonest = _forecastable[0]
                _sc = _soonest.get("confidence", "None")
                _hedge = ("" if _sc == "High" else
                          " — corroborate with another inspection before committing budget"
                          if _sc in ("Low", "None") else
                          " — moderate confidence")
                st.warning(f"⚠ Soonest predicted end of life: **{_soonest['manhole']}** "
                           f"in ~{_soonest['remaining_years']} year(s) "
                           f"(HI {_soonest['current_hi']}, declining {_soonest['rate_per_year']}/yr, "
                           f"{_sc.lower()} confidence){_hedge}.")


# ==========================================
# 3D Route (Sandbox) — "command center" digital twin
# ==========================================
elif page == "3D Route (Sandbox)":
    import hashlib
    import pydeck as pdk

    # Dark command-center styling for this page only.
    st.markdown("""<style>
    .cc-hdr{background:linear-gradient(90deg,#eef4fb,#e3edf7);border:1px solid #cddcec;
      border-radius:10px;padding:12px 18px;margin-bottom:10px;display:flex;
      align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;}
    .cc-title{color:#1b2a3a;font-size:18px;font-weight:800;letter-spacing:0.5px;}
    .cc-sub{color:#6b829b;font-size:11px;letter-spacing:0.5px;}
    .cc-chip{display:inline-flex;flex-direction:column;align-items:center;
      background:#ffffff;border:1px solid #d4e0ec;border-radius:8px;padding:6px 14px;}
    .cc-chip .n{font-size:20px;font-weight:800;line-height:1;}
    .cc-chip .l{font-size:9px;color:#7089a0;letter-spacing:1px;text-transform:uppercase;margin-top:3px;}
    </style>""", unsafe_allow_html=True)

    _db_ok_3d = db.is_connected()
    _df3d = db.get_manholes_df() if _db_ok_3d else zone_data.get_default_manholes_df()

    if _df3d is None or _df3d.empty or "Latitude" not in _df3d.columns:
        st.info("No manhole GPS data available to plot. Connect a database with "
                "manhole coordinates, or use the demo data fallback.")
    else:
        _df3d = _df3d.copy()
        _df3d["Latitude"] = pd.to_numeric(_df3d["Latitude"], errors="coerce")
        _df3d["Longitude"] = pd.to_numeric(_df3d["Longitude"], errors="coerce")
        _df3d = _df3d.dropna(subset=["Latitude", "Longitude"])
        _df3d = _df3d[(_df3d["Latitude"] != 0.0) | (_df3d["Longitude"] != 0.0)]

        if _df3d.empty:
            st.info("Manhole rows exist but none have valid GPS coordinates.")
        else:
            # ── Condition (Health Index) ─────────────────────────────────
            _df3d["HI"] = pd.to_numeric(_df3d.get("Health Score", 0.0), errors="coerce").fillna(0.0)
            _simulated = bool((_df3d["HI"] == 0).all())
            if _simulated:
                # No real condition data — synthesize a stable spread so the sandbox
                # is meaningful to look at (clearly flagged below as simulated).
                _df3d["HI"] = _df3d["Name"].map(
                    lambda n: 20 + int(hashlib.md5(str(n).encode()).hexdigest(), 16) % 80
                ).astype(float)

            def _band_color(hi):
                if hi >= 70:  return "Good",     [46, 204, 113]
                if hi >= 50:  return "Fair",     [241, 196, 15]
                if hi >= 30:  return "Poor",     [230, 126, 34]
                return            "Critical", [231, 76, 60]

            _df3d["Band"] = _df3d["HI"].map(lambda h: _band_color(h)[0])
            _df3d["Color"] = _df3d["HI"].map(lambda h: _band_color(h)[1] + [210])
            _df3d["HId"] = _df3d["HI"].round(0).astype(int)
            _df3d["Elev"] = 50.0  # uniform column height; condition is shown by COLOR
            _hj_col = next((c for c in _df3d.columns if str(c).strip().lower() == "has joint"), None)
            _df3d["HasJoint"] = (pd.to_numeric(_df3d[_hj_col], errors="coerce").fillna(0).astype(int)
                                 if _hj_col else 0)
            _df3d["Zone"] = _df3d["Zone"] if "Zone" in _df3d.columns else ""

            # ── Command-center header + KPIs ─────────────────────────────
            _n = len(_df3d)
            _crit = int((_df3d["HI"] < 30).sum())
            _poor = int(((_df3d["HI"] >= 30) & (_df3d["HI"] < 50)).sum())
            _ok = int((_df3d["HI"] >= 70).sum())
            st.markdown(
                f'<div class="cc-hdr"><div>'
                f'<div class="cc-title">🛰️ UG-TWIN · Underground Cable Command</div>'
                f'<div class="cc-sub">Live condition map · manholes by GPS · 3D condition twin</div>'
                f'</div><div style="display:flex;gap:8px;">'
                f'<div class="cc-chip"><span class="n" style="color:#5dade2;">{_n}</span><span class="l">Manholes</span></div>'
                f'<div class="cc-chip"><span class="n" style="color:#2ecc71;">{_ok}</span><span class="l">Healthy</span></div>'
                f'<div class="cc-chip"><span class="n" style="color:#e67e22;">{_poor}</span><span class="l">Poor</span></div>'
                f'<div class="cc-chip"><span class="n" style="color:#e74c3c;">{_crit}</span><span class="l">Critical</span></div>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            # ── Controls ─────────────────────────────────────────────────
            _ca, _cb, _cc, _cd = st.columns([1, 1, 1, 1])
            with _ca:
                _pitch = st.slider("Tilt (3D pitch)", 0, 60, 45, 5)
            with _cb:
                _barscale = st.slider("Column height ×", 1, 80, 1, 1)
            with _cc:
                _show_routes = st.toggle("Show feeder routes", value=True)
            with _cd:
                _show_labels = st.toggle("Map labels", value=False)

            # ── Feeder routes (PathLayer) ────────────────────────────────
            _grp_col = "Zone"
            if "Feeder" in _df3d.columns and _df3d["Feeder"].astype(str).str.len().gt(0).any():
                _grp_col = "Feeder"

            def _seq(name):
                _m = re.search(r"(\d+)$", str(name))
                return int(_m.group(1)) if _m else 0

            _palette = [[0, 229, 255], [255, 82, 160], [124, 77, 255], [29, 233, 182],
                        [255, 193, 7], [156, 204, 101], [255, 112, 67], [186, 104, 200],
                        [77, 208, 225], [240, 98, 146]]
            _paths = []
            _grp_colors = {}   # group -> route color (for the legend; all groups)
            for _i, (_grp, _g) in enumerate(_df3d.groupby(_grp_col)):
                _clr = _palette[_i % len(_palette)]
                _grp_colors[str(_grp)] = _clr
                _g = _g.assign(_s=_g["Name"].map(_seq)).sort_values("_s")
                _coords = _g[["Longitude", "Latitude"]].values.tolist()
                if len(_coords) >= 2:
                    _paths.append({"name": str(_grp), "path": _coords, "color": _clr})

            _layers = []
            if _show_routes and _paths:
                _layers.append(pdk.Layer(
                    "PathLayer", data=_paths, get_path="path", get_color="color",
                    width_min_pixels=3, width_scale=1, get_width=4, pickable=False,
                ))
            # Manholes WITHOUT a joint = round columns. Manholes WITH a joint =
            # extruded STAR-shaped columns (real geometry, so it's reliable — no
            # fonts/icons). Both are uniform height and colored by condition.
            import math as _m
            _nonj = _df3d[_df3d["HasJoint"] == 0]
            _jnt = _df3d[_df3d["HasJoint"] == 1]
            _layers.append(pdk.Layer(
                "ColumnLayer", data=_nonj, get_position=["Longitude", "Latitude"],
                get_elevation="Elev", elevation_scale=_barscale, radius=24,
                get_fill_color="Color", radius_min_pixels=2,
                pickable=True, auto_highlight=True, extruded=True,
            ))

            def _star_polygon(lon, lat, ro=44.0, ri=18.0, n=5):
                _coslat = max(0.2, _m.cos(_m.radians(lat)))
                _p = []
                for _i in range(2 * n):
                    _a = _m.pi / 2 + _i * _m.pi / n            # first point toward north
                    _r = ro if _i % 2 == 0 else ri
                    _p.append([lon + _r * _m.cos(_a) / (111320.0 * _coslat),
                               lat + _r * _m.sin(_a) / 110540.0])
                _p.append(_p[0])
                return _p

            _star_cols = [{"polygon": _star_polygon(float(r["Longitude"]), float(r["Latitude"])),
                           "Elev": float(r["Elev"]), "Color": r["Color"], "Name": r["Name"],
                           "Zone": r["Zone"], "HId": int(r["HId"]), "Band": r["Band"]}
                          for _, r in _jnt.iterrows()]
            if _star_cols:
                _layers.append(pdk.Layer(
                    "PolygonLayer", data=_star_cols, get_polygon="polygon",
                    get_elevation="Elev", elevation_scale=_barscale,
                    get_fill_color="Color", extruded=True, wireframe=True,
                    get_line_color=[40, 40, 40], pickable=True, auto_highlight=True,
                ))

            # Feeder-name tags — small label sitting ON each route line at its
            # midpoint and rotated to follow the line, like the F0658 tag on the
            # 2D GPS map.
            _feeder_tags = []
            for _p in _paths:
                _pth = _p["path"]
                _mid = len(_pth) // 2
                _u, _v = _pth[max(0, _mid - 1)], _pth[_mid]
                if _u == _v and len(_pth) > 1:
                    _u, _v = _pth[0], _pth[1]
                _cl = max(0.2, _m.cos(_m.radians(_v[1])))
                _ang = _m.degrees(_m.atan2(_v[1] - _u[1], (_v[0] - _u[0]) * _cl))
                if _ang > 90:
                    _ang -= 180
                elif _ang < -90:
                    _ang += 180
                _feeder_tags.append({"Longitude": _v[0], "Latitude": _v[1],
                                     "z": 50.0 * _barscale + 12.0,   # above columns (same trick as the Zone pill)
                                     "label": _p["name"]})
            if _feeder_tags:
                # Same minimal config as the (working) Zone pill — extra props like
                # get_angle / borders silently stopped the label from rendering.
                _layers.append(pdk.Layer(
                    "TextLayer", data=_feeder_tags, get_text="label",
                    get_position=["Longitude", "Latitude", "z"],
                    get_size=14, size_units="pixels",
                    size_min_pixels=12, size_max_pixels=16,
                    get_color=[20, 20, 30], billboard=True,
                    font_family="sans-serif", font_weight="bold",
                    background=True, get_background_color=[255, 255, 255, 235],
                    pickable=False,
                ))

            # Zone tags — a blue "Zone N" pill floating above the columns.
            _zone_tags = ([{"Longitude": float(_g["Longitude"].mean()),
                            "Latitude": float(_g["Latitude"].mean()),
                            "z": 50.0 * _barscale + 35.0, "label": str(_z)}
                           for _z, _g in _df3d.groupby("Zone")]
                          if "Zone" in _df3d.columns else [])
            if _zone_tags:
                _layers.append(pdk.Layer(
                    "TextLayer", data=_zone_tags, get_text="label",
                    get_position=["Longitude", "Latitude", "z"],
                    get_size=13, size_units="pixels",
                    size_min_pixels=12, size_max_pixels=15,
                    get_color=[255, 255, 255], billboard=True,
                    font_family="sans-serif", font_weight="bold",
                    background=True, get_background_color=[41, 128, 185, 235],
                    pickable=False,
                ))

            # Basemap: use a Mapbox basemap when a token is configured, else Carto.
            # (The 3D effect is the extruded condition columns below — tilt to view.)
            _mapbox_key = db._cfg("MAPBOX_API_KEY", "")
            _view = pdk.ViewState(
                latitude=float(_df3d["Latitude"].mean()),
                longitude=float(_df3d["Longitude"].mean()),
                zoom=12, pitch=_pitch, bearing=0,
            )
            _tooltip = {"html": "<b>{Name}</b><br/>Zone: {Zone}<br/>"
                                "Health Index: {HId}<br/>Condition: {Band}",
                        "style": {"backgroundColor": "#ffffff", "color": "#1b2a3a",
                                  "fontSize": "11px", "border": "1px solid #d4e0ec"}}
            if _mapbox_key:
                _deck = pdk.Deck(
                    layers=_layers, initial_view_state=_view,
                    map_provider="mapbox",
                    map_style="mapbox://styles/mapbox/light-v11",
                    api_keys={"mapbox": _mapbox_key},
                    tooltip=_tooltip,
                )
            else:
                _map_style = (pdk.map_styles.CARTO_LIGHT if _show_labels
                              else pdk.map_styles.CARTO_LIGHT_NO_LABELS)
                _deck = pdk.Deck(
                    layers=_layers, initial_view_state=_view,
                    map_provider="carto", map_style=_map_style, tooltip=_tooltip,
                )
            st.pydeck_chart(_deck, use_container_width=True, height=620)
            st.caption("🧊 Each manhole is a uniform **3D column colored by condition** · "
                       "jointed manholes are drawn as **★-shaped columns** · use the **Tilt** slider (or drag) to view in 3D."
                       + ("" if _mapbox_key else
                          "  ·  Add a **MAPBOX_API_KEY** secret for a Mapbox basemap."))

            # ── Legend panel: feeder route colors + condition key ────────
            def _rgb(c):
                return f"rgb({c[0]},{c[1]},{c[2]})"

            _route_items = "".join(
                f'<div style="display:flex;align-items:center;gap:7px;margin:3px 0;">'
                f'<span style="width:18px;height:4px;border-radius:2px;background:{_rgb(_c)};"></span>'
                f'<span style="color:#334a5e;font-size:11px;">{_name}</span></div>'
                for _name, _c in sorted(_grp_colors.items())
            ) if _show_routes else '<div style="color:#8aa0b5;font-size:11px;">Routes hidden</div>'

            _cond_key = [("Good (HI ≥ 70)", [46, 204, 113]), ("Fair (50–69)", [241, 196, 15]),
                         ("Poor (30–49)", [230, 126, 34]), ("Critical (< 30)", [231, 76, 60])]
            _cond_items = "".join(
                f'<div style="display:flex;align-items:center;gap:7px;margin:3px 0;">'
                f'<span style="width:12px;height:12px;border-radius:3px;background:{_rgb(_c)};"></span>'
                f'<span style="color:#334a5e;font-size:11px;">{_lbl}</span></div>'
                for _lbl, _c in _cond_key
            )

            _lc1, _lc2 = st.columns(2)
            with _lc1:
                st.markdown(
                    f'<div style="background:#ffffff;border:1px solid #d4e0ec;border-radius:8px;padding:10px 14px;">'
                    f'<div style="color:#7089a0;font-size:10px;letter-spacing:1px;text-transform:uppercase;'
                    f'margin-bottom:5px;">Feeder routes ({_grp_col})</div>{_route_items}</div>',
                    unsafe_allow_html=True,
                )
            with _lc2:
                st.markdown(
                    f'<div style="background:#ffffff;border:1px solid #d4e0ec;border-radius:8px;padding:10px 14px;">'
                    f'<div style="color:#7089a0;font-size:10px;letter-spacing:1px;text-transform:uppercase;'
                    f'margin-bottom:5px;">Condition (column color)</div>{_cond_items}'
                    f'<div style="color:#8aa0b5;font-size:10px;margin-top:6px;">Redder = worse · ★-shaped column = has a joint</div></div>',
                    unsafe_allow_html=True,
                )

            st.caption(
                f"{_n} manholes • routes grouped by {_grp_col} • "
                + ("⚠️ condition is **simulated** (no inspection data found) — connect the DB for real values."
                   if _simulated else "live condition data.")
            )
