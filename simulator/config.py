"""Settings shared by every script.

Plain terms: this file says WHERE things live. The database address is read
from the environment variable SIM_DB_URL so your MySQL password never has to
be written into the code. Example (PowerShell / bash):

    SIM_DB_URL=mysql+pymysql://root:YOURPASSWORD@localhost:3306/dc_simulator
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"            # downloaded files, never edited by hand
BOUNDARY_DIR = DATA_DIR / "boundaries"  # map polygons used for pin lookup

def _secret(name: str):
    """Read a setting from the environment, or from Streamlit secrets when the
    app runs on Streamlit Community Cloud (secrets.toml / the app's Secrets box)."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:   # not running under Streamlit, or no secrets file
        return None


DB_URL = _secret("SIM_DB_URL") or "mysql+pymysql://root:@localhost:3306/dc_simulator"
NLR_API_KEY = _secret("NLR_API_KEY")

# ---- Download sources (every number in the app traces back to one of these) ----
SOURCES = {
    # EPA eGRID2023 (released Jan 2025, Revision 2 on 2025-06-12) is the latest
    # release as of Dec 2026. Page: https://www.epa.gov/egrid/detailed-data
    "egrid_data": {
        "url": "https://www.epa.gov/system/files/documents/2025-06/egrid2023_data_rev2.xlsx",
        "file": "egrid2023_data_rev2.xlsx",
        "citation": "U.S. EPA, eGRID2023 (Revision 2, June 2025), https://www.epa.gov/egrid",
        "year": 2023,
    },
    # Page: https://www.epa.gov/egrid/egrid-mapping-files
    "egrid_shapes": {
        "url": "https://www.epa.gov/system/files/other-files/2025-01/egrid2023_subregions.zip",
        "file": "egrid2023_subregions.zip",
        "citation": "U.S. EPA, eGRID2023 subregion shapefile, https://www.epa.gov/egrid/egrid-mapping-files",
        "year": 2023,
    },
    # WRI Aqueduct 4.0 water risk data (CC BY 4.0).
    # Page: https://www.wri.org/data/aqueduct-global-maps-40-data
    "aqueduct": {
        "url": "https://files.wri.org/aqueduct/aqueduct-4-0-water-risk-data.zip",
        "file": "aqueduct-4-0-water-risk-data.zip",
        "citation": "Kuzma, S. et al. 2023. Aqueduct 4.0: Updated decision-relevant global water risk indicators. WRI. Source: WRI Aqueduct, accessed on {date}",
        "year": 2023,
    },
    # Berkeley Lab / Virginia Tech "Water IMPACT" hourly factors by balancing
    # authority, published on HydroShare (CC BY 4.0). The interactive tool
    # (waterimpacttool.lbl.gov) sits behind a browser check, so scripts use
    # the HydroShare copy. 2022 is the latest year posted (checked Dec 2026).
    "water_impact": {
        "hydroshare_id": "2f54448714554f83b9655da108f0fd3f",
        "hydroshare_name": "Water IMPACT-Data_Consumption_2022_v1.1.csv",
        "file": "water_impact_consumption_2022_v1.1.csv",
        "citation": ("Siddik, Shehabi, Rao & Marston (2024), Water Resources Research 60(12), "
                     "e2024WR038350; data: HydroShare 2f54448714554f83b9655da108f0fd3f (CC BY 4.0)"),
        "year": 2022,
    },
    # EIA-861 historical state sales, revenue and price ("Total Electric
    # Industry" sheet). Page: https://www.eia.gov/electricity/data/state/
    "eia_prices": {
        "url": "https://www.eia.gov/electricity/data/state/xls/861/HS861%202010-.xlsx",
        "file": "eia_hs861_2010-.xlsx",
        "citation": "U.S. EIA, Form EIA-861 state historical tables (HS861 2010-), Total Electric Industry, industrial price",
    },
    # Balancing-authority (grid operator) outlines, non-overlapping, keyed by
    # EIA-930 BA code. From the open-source Electricity Maps project (AGPL-3.0),
    # whose U.S. zones follow EIA-930 BAs. The federal HIFLD "Control Areas"
    # layer was retired in Aug 2025 and its NASA mirror was unreachable.
    "ba_zones": {
        "url": "https://raw.githubusercontent.com/electricitymaps/electricitymaps-contrib/master/geo/world.geojson",
        "file": "electricitymaps_world.geojson",
        "citation": "Electricity Maps contrib, geo/world.geojson (AGPL-3.0), US zones = EIA-930 balancing authorities",
    },
    # Census ACS 2020-2024 5-year estimates, table-based summary file (bulk,
    # no API key). B01003 = total population, B19013 = median household income.
    "acs_pop": {"url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b01003.dat", "file": "acsdt5y2024-b01003.dat",
                "citation": "U.S. Census Bureau, ACS 2020-2024 5-year, table B01003"},
    "acs_income": {"url": "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b19013.dat", "file": "acsdt5y2024-b19013.dat",
                   "citation": "U.S. Census Bureau, ACS 2020-2024 5-year, table B19013"},
    # Census 2024 Gazetteer: an internal point (lat/lon) for every tract / place.
    "gaz_tracts": {"url": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_tracts_national.zip", "file": "2024_Gaz_tracts_national.zip",
                   "citation": "U.S. Census Bureau, 2024 Gazetteer Files, census tracts"},
    "gaz_places": {"url": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip", "file": "2024_Gaz_place_national.zip",
                   "citation": "U.S. Census Bureau, 2024 Gazetteer Files, places"},
    "gaz_counties": {"url": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip", "file": "2024_Gaz_counties_national.zip",
                     "citation": "U.S. Census Bureau, 2024 Gazetteer Files, counties"},
    # EIA-930 hourly grid monitor, six-month bulk files (no API key needed).
    # Page: https://www.eia.gov/electricity/gridmonitor/about
    "eia930_h1": {"url": "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2025_Jan_Jun.csv", "file": "EIA930_BALANCE_2025_Jan_Jun.csv",
                  "citation": "U.S. EIA, Hourly Electric Grid Monitor (Form EIA-930), 2025"},
    "eia930_h2": {"url": "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2025_Jul_Dec.csv", "file": "EIA930_BALANCE_2025_Jul_Dec.csv",
                  "citation": "U.S. EIA, Hourly Electric Grid Monitor (Form EIA-930), 2025"},
    # EJScreen 2.3 (2024 data), archived after EPA removed EJScreen in Feb 2025.
    # Harvard Dataverse doi:10.7910/DVN/RLR5AX (CC0), mirrored by Public
    # Environmental Data Partners. FROZEN: will not be updated by EPA.
    "ejscreen": {"url": "https://dataverse.harvard.edu/api/access/datafile/10775979",
                 "file": "EJScreen_2024_Tract_with_AS_CNMI_GU_VI.csv",
                 "citation": "EPA EJScreen 2.3 (2024), archived copy, Harvard Dataverse doi:10.7910/DVN/RLR5AX (CC0); frozen, not updated by EPA"},
}
