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


FEEDERS = ["F0658"]

def get_zone_names():
    return ["All Zones"] + list(ZONES.keys()) + FEEDERS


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
