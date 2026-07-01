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
    # "All Zones" + 9 zones, plus any feeders (e.g. F0658) appended to the selector
    for i in range(1, 10):
        assert f"Zone {i}" in names, f"Zone {i} missing"
    assert len(names) >= 10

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
