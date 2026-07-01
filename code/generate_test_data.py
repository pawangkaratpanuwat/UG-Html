"""
generate_test_data.py — realistic FULL-SYSTEM test dataset for the UG cable app.

One row = one physical manhole on one inspection date (phases A/B/C embedded).
Covers MV (22 kV) + HV (115 kV) feeders across 5 zones, with THREE inspection
cycles (2021 / 2023 / 2025) so trend charts, forecasting and degradation are
visible. Criticality fields (Voltage Class / Redundancy / Load Factor) are
populated so the risk matrix spreads across all four levels.

Run:    python generate_test_data.py
Output: test_data.xlsx  (same folder)
Import: Inspection Sheet -> Upload Excel (.xlsx) -> Import to MySQL

==========================================================================
REALISM SOURCES (degradation grounded in real practice)
==========================================================================
  IEEE 400.2-2013 Table 2  — VLF Tan-delta condition bands (PE/XLPE, percent)
  IEEE 400.3-2006 / IEC 60270 — partial-discharge measurement & magnitude
  IEC 60840 (HV) / IEC 60502-2 (MV) — class-dependent PD acceptance
  IEC 60885-3              — PD early-warning crosses one cycle before IR drop
  IEC 60505                — thermal (Arrhenius) insulation ageing
  IEEE 575-2014            — sheath/bonding current criteria
  CIGRE TB 815 / TB 841    — XLPE service experience & water-tree breakdown

  Water-tree breakthrough (F0658-C): IR 16,500 -> 6,500 -> 480 MOhm,
      PD 8 -> 45 -> 88 pC, Tan-d 0.3 -> 0.9 -> 2.5 % over the three cycles.
  Joint PD early warning (F0658-B): PD reaches Monitor in 2023, IR collapses 2025.
  MV thermal ageing (F22-A): steady Tan-d / PD creep; PD > 100 pC = Action (MV).
==========================================================================
"""

import os
import random as _rnd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# Oldest first so MySQL MAX(id) (latest import) == newest inspection date.
DATES = ["2021-05-15", "2023-05-20", "2025-06-10"]

N, M, AB = "Normal", "Monitor", "Abnormal"
_RANK = {N: 0, M: 1, AB: 2}

HEADERS = [
    "Zone", "Manhole Name", "Feeder",
    "Manhole Location", "Cable Code", "Cable Type", "Cable Manufacturer",
    "Cross Section (mm2)", "Mfg Year",
    "Inspect Date", "Ambient Temp (C)", "Humidity (%)",
    "Joint Type",
    "Link Box A", "Link Box B", "Link Box C",
    "Visual Jacket A", "Visual Jacket B", "Visual Jacket C",
    "Visual Joint A", "Visual Joint B", "Visual Joint C",
    "Visual Shield A", "Visual Shield B", "Visual Shield C",
    "IR Status A", "IR Status B", "IR Status C",
    "PD Status A", "PD Status B", "PD Status C",
    "Current A", "Current B", "Current C",
    "Latitude", "Longitude", "Has Joint",
    "IR Value (MOhm)", "PD Value (pC)", "Tan Delta (%)",
    "IR Jt A (°C)", "IR Jt B (°C)", "IR Jt C (°C)",
    "IR Gw A (°C)", "IR Gw B (°C)", "IR Gw C (°C)",
    "PD NF-A (mV)", "PD Co-A (mV)", "PD Su-A (mV)", "PD In-A (mV)",
    "PD NF-B (mV)", "PD Co-B (mV)", "PD Su-B (mV)", "PD In-B (mV)",
    "PD NF-C (mV)", "PD Co-C (mV)", "PD Su-C (mV)", "PD In-C (mV)",
    "I CtRm-A (A)", "I NoJt-A (A)", "I FrSr-A (A)", "I ToLd-A (A)",
    "I CtRm-B (A)", "I NoJt-B (A)", "I FrSr-B (A)", "I ToLd-B (A)",
    "I CtRm-C (A)", "I NoJt-C (A)", "I FrSr-C (A)", "I ToLd-C (A)",
    "Sh AG-V1 (A)", "Sh AB-V1 (A)", "Sh AC-V1 (A)",
    "Sh BG-V2 (A)", "Sh CG-V2 (A)", "Sh BC-V2 (A)",
    "Voltage Class", "Redundancy", "Load Factor",
]
N_COLS = len(HEADERS)            # 79
N_CRIT = 3                       # trailing criticality columns
STATUS_COLS = set(range(14, 35)) # per-phase status fields (Link Box .. Current)

FILL = {N: PatternFill("solid", fgColor="D4EDDA"),
        M: PatternFill("solid", fgColor="FFF3CD"),
        AB: PatternFill("solid", fgColor="F8D7DA")}
FONT_STATUS = {N:  Font(color="155724", bold=True, size=9),
               M:  Font(color="856404", bold=True, size=9),
               AB: Font(color="721C24", bold=True, size=9)}
HDR_FILL = PatternFill("solid", fgColor="1565C0")
HDR_FONT = Font(bold=True, color="FFFFFF", size=10)
THIN = Side(style="thin", color="CCCCCC")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


# =============================================================================
# Status derived from measured values — keeps the data internally consistent
# with the engine's IEEE/IEC bands (criteria.py).
# =============================================================================
def s_ir(ir):                       # insulation resistance, MOhm (higher = better)
    return AB if ir < 2000 else (M if ir < 8000 else N)

def s_pd(pd, hv):                   # partial discharge, pC (HV stricter than MV)
    ab, mo = (50, 20) if hv else (100, 40)
    return AB if pd > ab else (M if pd > mo else N)

def s_td(td):                       # tan delta, percent (IEEE 400.2-2013)
    return AB if td > 5 else (M if td > 0.4 else N)

def worst(*s):
    return max(s, key=_RANK.get)

def healthy(hv, didx):
    """Baseline healthy XLPE values with mild per-cycle ageing drift."""
    if hv:
        return (35000 - didx * 1500, 2.0 + didx * 0.3, 0.030 + didx * 0.005)
    return (20000 - didx * 1200, 3.0 + didx * 0.5, 0.080 + didx * 0.010)


# =============================================================================
# Feeders.  defects[phase][section] = [(ir,pd,td) @2021, @2023, @2025].
# sheath[section] = phases with bonding/sheath Monitor.  Everything else healthy.
# =============================================================================
def _line_gps(lat0, lon0, n, dlat=0.0018, dlon=0.0):
    return [(round(lat0 + i * dlat, 6), round(lon0 + i * dlon, 6)) for i in range(n)]

GPS_F0658 = [
    (12.677660, 101.135000), (12.677940, 101.135071), (12.677960, 101.135745),
    (12.677952, 101.137601), (12.677947, 101.138769), (12.679945, 101.138889),
    (12.681681, 101.138837), (12.683436, 101.138867), (12.685194, 101.138940),
    (12.686922, 101.138930), (12.688225, 101.138953), (12.689017, 101.138888),
    (12.690340, 101.138993), (12.690339, 101.140575), (12.690316, 101.140744),
    (12.690671, 101.141335), (12.689915, 101.142319), (12.689139, 101.142384),
]

FEEDERS = [
    {   # ---- HV anchor: real F0658 route, ageing mix, water-tree on Phase C ----
        "feeder": "F0658", "zone": "Zone 2", "hv": True,
        "cable_type": "XLPE 1x400 mm2 115 kV", "mfg": "Prysmian", "xsec": 400,
        "mfg_year": "2009", "loc": "GSPP2&3 to BST-NBL Route", "prefix": "MH-MTP",
        "redundancy": "radial", "load_factor": 0.8, "ambient": (33.0, 67.0),
        "gps": GPS_F0658, "n": 18,
        "joints": {"05", "08", "13", "14"},
        "defects": {
            # Phase B — joint PD early warning (Monitor 2023) then IR collapse 2025
            "B": {
                "07": [(22000, 3, 0.05), (12000, 22, 0.10), (8500, 16, 0.11)],
                "08": [(21000, 3, 0.05), (11000, 25, 0.11), (7800, 17, 0.12)],
                "13": [(23000, 3, 0.05), (13000, 21, 0.10), (8800, 14, 0.10)],
                "14": [(22000, 3, 0.05), (12500, 20, 0.09), (9200, 12, 0.09)],
            },
            # Phase C — water-tree breakthrough at 05/06/13; mild monitors elsewhere
            "C": {
                "04": [(14000, 6, 0.30), (10000, 10, 0.45), (7500, 15, 0.55)],
                "05": [(16500, 8, 0.30), (6500, 45, 0.90), (480, 88, 2.50)],
                "06": [(15000, 9, 0.32), (6000, 40, 0.85), (380, 75, 2.30)],
                "07": [(13000, 7, 0.30), (10500, 11, 0.42), (9200, 14, 0.50)],
                "08": [(13500, 7, 0.28), (11000, 10, 0.40), (9500, 13, 0.48)],
                "12": [(12500, 8, 0.34), (9500, 12, 0.50), (8200, 16, 0.60)],
                "13": [(17000, 7, 0.28), (7000, 38, 0.80), (520, 70, 2.10)],
                "14": [(13000, 8, 0.33), (10000, 13, 0.55), (7200, 18, 0.65)],
                "15": [(13500, 7, 0.30), (10500, 11, 0.45), (9500, 14, 0.52)],
            },
        },
        "sheath": {"06": {"C"}, "13": {"C"}},
    },
    {   # ---- HV new feeder, healthy baseline ----
        "feeder": "F0421", "zone": "Zone 1", "hv": True,
        "cable_type": "XLPE 1x400 mm2 115 kV", "mfg": "Prysmian", "xsec": 400,
        "mfg_year": "2018", "loc": "MTP-West Route", "prefix": "MH-Z1",
        "redundancy": "meshed", "load_factor": 0.4, "ambient": (30.5, 62.0),
        "gps": _line_gps(12.673, 101.047, 8, dlat=0.0020), "n": 8,
        "joints": {"05"}, "defects": {}, "sheath": {},
    },
    {   # ---- HV mid-age feeder, one joint drifting to Monitor ----
        "feeder": "F0825", "zone": "Zone 3", "hv": True,
        "cable_type": "XLPE 1x400 mm2 115 kV", "mfg": "Nexans", "xsec": 400,
        "mfg_year": "2016", "loc": "BST-NBL to SB-North Route", "prefix": "MH-Z3",
        "redundancy": "partial", "load_factor": 0.5, "ambient": (32.0, 66.0),
        "gps": _line_gps(12.767, 101.136, 8, dlat=0.0020, dlon=0.0006), "n": 8,
        "joints": {"04"},
        "defects": {
            "C": {"04": [(12000, 6, 0.30), (11000, 9, 0.42), (10000, 11, 0.50)],
                  "05": [(20000, 4, 0.20), (16000, 7, 0.35), (14000, 9, 0.45)]},
        },
        "sheath": {},
    },
    {   # ---- MV 22 kV old distribution feeder: thermal ageing, MV-class PD ----
        "feeder": "F22-A", "zone": "Zone 8", "hv": False,
        "cable_type": "XLPE 1x240 mm2 22 kV", "mfg": "Bangkok Cable", "xsec": 240,
        "mfg_year": "2008", "loc": "GPPP2&3 22kV Distribution", "prefix": "MH-Z8",
        "redundancy": "radial", "load_factor": 0.7, "ambient": (34.0, 70.0),
        "gps": _line_gps(12.670, 101.155, 10, dlat=0.0015, dlon=0.0008), "n": 10,
        "joints": {"03", "07"},
        "defects": {
            # MV PD action threshold is >100 pC; section 03/07 reach Action by 2025
            "C": {
                "03": [(8000, 30, 0.50), (5000, 75, 1.20), (2500, 135, 2.80)],
                "07": [(9000, 28, 0.48), (5500, 70, 1.10), (2800, 125, 2.60)],
                "05": [(12000, 18, 0.35), (9000, 42, 0.70), (7000, 60, 0.95)],
            },
            "B": {
                "03": [(11000, 12, 0.30), (8500, 30, 0.55), (6500, 48, 0.85)],
            },
        },
        "sheath": {"07": {"C"}},
    },
    {   # ---- MV 22 kV newer feeder: healthy with one Monitor section ----
        "feeder": "F22-B", "zone": "Zone 5", "hv": False,
        "cable_type": "XLPE 1x240 mm2 22 kV", "mfg": "Thai Yazaki", "xsec": 240,
        "mfg_year": "2019", "loc": "ROC 22kV Feeder", "prefix": "MH-Z5",
        "redundancy": "partial", "load_factor": 0.3, "ambient": (31.0, 64.0),
        "gps": _line_gps(12.700, 101.118, 8, dlat=0.0016, dlon=0.0005), "n": 8,
        "joints": {"04"},
        "defects": {
            "C": {"06": [(14000, 22, 0.30), (12000, 35, 0.40), (10000, 48, 0.55)]},
        },
        "sheath": {},
    },
]


# =============================================================================
# Measurement-table generator (IR thermography, PD pattern mV, currents, sheath)
# =============================================================================
def _table_vals(ir_a, pd_a, ir_b, pd_b, ir_c, pd_c, has_j, sfx, didx):
    r = _rnd.Random(hash((ir_a, pd_a, ir_b, pd_b, ir_c, pd_c, int(has_j), sfx, didx)))

    def _ir_t(status):
        if status == AB:
            return round(r.uniform(68, 82), 1), round(r.uniform(63, 77), 1)
        if status == M:
            return round(r.uniform(48, 62), 1), round(r.uniform(44, 57), 1)
        return round(r.uniform(32, 42), 1), round(r.uniform(28, 37), 1)

    jt_a, gw_a = _ir_t(ir_a)
    jt_b, gw_b = _ir_t(ir_b)
    jt_c, gw_c = _ir_t(ir_c)

    def _pd(status):
        if status == AB:
            return [round(r.uniform(0.1, 0.5), 2), round(r.uniform(5, 20), 2),
                    round(r.uniform(40, 80), 2), round(r.uniform(30, 60), 2)]
        if status == M:
            return [round(r.uniform(0.2, 1.0), 2), round(r.uniform(8, 30), 2),
                    round(r.uniform(1, 5), 2), round(r.uniform(0.5, 3), 2)]
        return [round(r.uniform(0.1, 1.5), 2), round(r.uniform(0.0, 0.3), 2),
                round(r.uniform(0.0, 0.2), 2), round(r.uniform(0.0, 0.1), 2)]

    pda, pdb, pdc = _pd(pd_a), _pd(pd_b), _pd(pd_c)

    def _cu(base, hj):
        return [round(base * r.uniform(0.99, 1.01), 1),
                round(base * r.uniform(0.98, 1.00), 1) if hj else round(base * r.uniform(0.99, 1.01), 1),
                round(base, 1),
                round(base * r.uniform(0.97, 0.99), 1)]

    cu_a = _cu(round(r.uniform(280, 340), 1), has_j)
    cu_b = _cu(round(r.uniform(275, 335), 1), has_j)
    cu_c = _cu(round(r.uniform(270, 330), 1), has_j)

    worst_ir = worst(ir_a, ir_b, ir_c)
    worst_pd = worst(pd_a, pd_b, pd_c)
    if worst_ir == AB or worst_pd == AB:
        sb = r.uniform(40, 80)
    elif worst_ir == M or worst_pd == M or has_j:
        sb = r.uniform(20, 50)
    else:
        sb = r.uniform(5, 15)
    sh_v1 = [round(sb * r.uniform(0.9, 1.1), 1) for _ in range(3)]
    sh_v2 = [round(sb * r.uniform(0.9, 1.1), 1) for _ in range(3)]

    return (jt_a, jt_b, jt_c, gw_a, gw_b, gw_c,
            *pda, *pdb, *pdc, *cu_a, *cu_b, *cu_c, *sh_v1, *sh_v2)


# =============================================================================
# Row builder — one row per (manhole, date), phases A/B/C embedded.
# =============================================================================
def _phase_meas(fd, phase, sfx, didx):
    """Return (ir, pd, td) for a phase/section/date: trajectory if defective, else healthy."""
    traj = fd["defects"].get(phase, {}).get(sfx)
    if traj:
        ir, pd, td = traj[didx]
        return float(ir), float(pd), float(td)
    return healthy(fd["hv"], didx)


def build_feeder_rows(fd):
    rows = []
    hv = fd["hv"]
    suffixes = [f"{i:02d}" for i in range(1, fd["n"] + 1)]
    for didx, date in enumerate(DATES):
        for i, sfx in enumerate(suffixes):
            lat, lon = fd["gps"][i]
            mh = f"{fd['prefix']}-{sfx}"
            code = f"CB-{fd['feeder']}-{sfx}"
            loc = f"{fd['loc']}, Sec {sfx}"
            has_j = 1 if sfx in fd["joints"] else 0
            jt = "Solidly ground cable" if has_j else "No splices"

            meas = {p: _phase_meas(fd, p, sfx, didx) for p in ("A", "B", "C")}
            sh_phases = fd["sheath"].get(sfx, set())

            def _row_phase(p):
                ir, pd, td = meas[p]
                ir_stat = worst(s_ir(ir), s_td(td))
                pd_stat = s_pd(pd, hv)
                cur = M if p in sh_phases else N
                jacket = M if (ir_stat == AB or pd_stat == AB) else N
                link = M if (has_j and pd_stat == AB) else N
                return ir_stat, pd_stat, link, jacket, cur

            ir_a, pd_a, lb_a, vj_a, cur_a = _row_phase("A")
            ir_b, pd_b, lb_b, vj_b, cur_b = _row_phase("B")
            ir_c, pd_c, lb_c, vj_c, cur_c = _row_phase("C")

            ir_v = min(meas["A"][0], meas["B"][0], meas["C"][0])
            pd_v = max(meas["A"][1], meas["B"][1], meas["C"][1])
            td_v = max(meas["A"][2], meas["B"][2], meas["C"][2])

            tbl = _table_vals(ir_a, pd_a, ir_b, pd_b, ir_c, pd_c, has_j, sfx, didx)

            rows.append([
                fd["zone"], mh, fd["feeder"],
                loc, code, fd["cable_type"], fd["mfg"],
                fd["xsec"], fd["mfg_year"],
                date, round(fd["ambient"][0] + didx * 0.5, 1), round(fd["ambient"][1], 1),
                jt,
                lb_a, lb_b, lb_c,
                vj_a, vj_b, vj_c,
                N, N, N,                 # Visual Joint A/B/C
                N, N, N,                 # Visual Shield A/B/C
                ir_a, ir_b, ir_c,
                pd_a, pd_b, pd_c,
                cur_a, cur_b, cur_c,
                lat, lon, has_j,
                round(ir_v), round(pd_v, 1), round(td_v, 3),
                *tbl,
                "HV" if hv else "MV", fd["redundancy"], fd["load_factor"],
            ])
    return rows


def build_rows():
    rows = []
    for fd in FEEDERS:
        rows += build_feeder_rows(fd)
    return rows


# =============================================================================
# Excel writer
# =============================================================================
def _feeder_summary():
    """Compute per-feeder latest-cycle Critical/Warning counts for the summary sheet."""
    out = []
    last = len(DATES) - 1
    for fd in FEEDERS:
        crit = warn = 0
        suffixes = [f"{i:02d}" for i in range(1, fd["n"] + 1)]
        for sfx in suffixes:
            worst_stat = N
            for p in ("A", "B", "C"):
                ir, pd, td = _phase_meas(fd, p, sfx, last)
                st = worst(s_ir(ir), s_td(td), s_pd(pd, fd["hv"]))
                worst_stat = worst(worst_stat, st)
            if worst_stat == AB:
                crit += 1
            elif worst_stat == M:
                warn += 1
        out.append((fd, crit, warn))
    return out


def write_excel(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inspections"
    ws.row_dimensions[1].height = 38

    for ci, h in enumerate(HEADERS, 1):
        c = ws.cell(row=1, column=ci, value=h)
        c.font = HDR_FONT
        c.fill = HDR_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER

    for ci in range(14, 17): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="00695C")
    for ci in range(17, 20): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="2E7D32")
    for ci in range(20, 23): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="1B5E20")
    for ci in range(23, 26): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="0D47A1")
    for ci in range(26, 29): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="BF360C")
    for ci in range(29, 32): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="4A148C")
    for ci in range(32, 35): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="283593")
    for ci in range(38, 41): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="37474F")
    for ci in range(41, 47): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="004D40")
    for ci in range(47, 59): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="4A148C")
    for ci in range(59, 71): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="BF360C")
    for ci in range(71, 77): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="1B5E20")
    for ci in range(77, 80): ws.cell(row=1, column=ci).fill = PatternFill("solid", fgColor="6A1B9A")  # criticality

    rows = build_rows()
    for ri, row in enumerate(rows, 2):
        for ci, val in enumerate(row, 1):
            c = ws.cell(row=ri, column=ci, value=val)
            c.border = BORDER
            c.alignment = Alignment(vertical="center")
            if ci in STATUS_COLS and isinstance(val, str) and val in FILL:
                c.fill = FILL[val]
                c.font = FONT_STATUS[val]
        for ci_n in range(38, 77):
            nc = ws.cell(row=ri, column=ci_n)
            nc.alignment = Alignment(horizontal="right", vertical="center")
            nc.number_format = "0.0" if ci_n >= 41 else "#,##0"
            if ci_n in (38, 39, 40):
                nc.number_format = "#,##0.0" if ci_n == 39 else ("0.000" if ci_n == 40 else "#,##0")
        ws.cell(row=ri, column=79).number_format = "0.00"  # Load Factor
        ws.cell(row=ri, column=79).alignment = Alignment(horizontal="right", vertical="center")

    COL_W = {
        1: 10, 2: 18, 3: 10, 4: 30, 5: 14, 6: 26, 7: 16,
        8: 14, 9: 12, 10: 14, 11: 13, 12: 11, 13: 22,
        **{ci: 11 for ci in range(14, 38)},
        38: 15, 39: 14, 40: 13,
        **{ci: 12 for ci in range(41, 77)},
        77: 13, 78: 13, 79: 12,
    }
    for ci, w in COL_W.items():
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions

    # ---- Sheet 2: Expected Results ----
    ws2 = wb.create_sheet("Expected Results")
    ws2.column_dimensions["A"].width = 30
    ws2.column_dimensions["B"].width = 70

    def hdr2(row, text):
        c = ws2.cell(row=row, column=1, value=text)
        c.font = Font(bold=True, size=12, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1565C0")
        c.alignment = Alignment(horizontal="center")
        ws2.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        ws2.row_dimensions[row].height = 22

    def row2(row, label, val, color=None):
        ws2.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
        ws2.cell(row=row, column=2, value=val).font = Font(size=10, color=color or "000000")

    total = len(rows)
    hdr2(1, f"UG System — Expected Display After Import  (cycles: {', '.join(DATES)})")
    row2(2, "Total rows", f"{total}  ({total // len(DATES)} manholes x {len(DATES)} inspection dates)")
    r = 4
    for fd, crit, warn in _feeder_summary():
        hdr2(r, f"{fd['feeder']} — {fd['zone']} — {'HV 115kV' if fd['hv'] else 'MV 22kV'} "
                f"({fd['n']} MH, {fd['redundancy']}, load {fd['load_factor']})")
        row2(r + 1, "Install / cable", f"{fd['mfg_year']}  {fd['cable_type']}")
        row2(r + 2, "Joints", ", ".join(sorted(fd["joints"])) or "none")
        row2(r + 3, "Latest-cycle Critical (Abnormal)", str(crit), "B71C1C")
        row2(r + 4, "Latest-cycle Warning (Monitor)", str(warn), "E65100")
        r += 6

    hdr2(r, "Criticality drives the risk matrix")
    row2(r + 1, "HV radial high-load (F0658)", "consequence ~5  ->  Critical when health low")
    row2(r + 2, "MV radial (F22-A)", "consequence ~3-4  ->  High at Action-level PD")
    row2(r + 3, "Meshed / partial / low-load", "consequence ~2-3  ->  spreads matrix to Low/Medium")

    # ---- Sheet 3: Data Summary (degradation trajectories) ----
    ws3 = wb.create_sheet("Data Summary")
    ws3.column_dimensions["A"].width = 22
    for j, h in enumerate(["Feeder / Section / Phase", f"{DATES[0]} (IR/PD/Td)",
                           f"{DATES[1]} (IR/PD/Td)", f"{DATES[2]} (IR/PD/Td)"], 1):
        cc = ws3.cell(row=1, column=j, value=h)
        cc.font = HDR_FONT
        cc.fill = HDR_FILL
        if j > 1:
            ws3.column_dimensions[get_column_letter(j)].width = 24
    rr = 2
    for fd in FEEDERS:
        for phase, secs in fd["defects"].items():
            for sfx, traj in secs.items():
                ws3.cell(row=rr, column=1, value=f"{fd['feeder']} {sfx} Ph{phase}")
                for k, (ir, pd, td) in enumerate(traj):
                    ws3.cell(row=rr, column=2 + k,
                             value=f"{ir:,} MΩ / {pd} pC / {td}%")
                rr += 1

    wb.save(path)

    print(f"\nSaved: {path}")
    print(f"   {total} rows  ({total // len(DATES)} manholes x {len(DATES)} dates)")
    for fd in FEEDERS:
        print(f"   {fd['feeder']:6s} {fd['zone']:7s} {'HV' if fd['hv'] else 'MV':2s}  "
              f"{fd['n']:2d} MH  {fd['redundancy']:7s} load {fd['load_factor']}")
    print("\n  Import: Inspection Sheet > Upload Excel (.xlsx) > Import to MySQL")


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_data.xlsx")
    write_excel(out)
