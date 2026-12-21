"""Community profile data: environmental burden per census tract (archived EJScreen 2.3).

Plain terms: EPA's EJScreen ranked every neighborhood on pollution and
demographic indicators as national percentiles (0 = least burdened, 100 =
most). EPA took the tool down in February 2025; the last version (2.3, 2024
data) was archived on Harvard Dataverse (CC0). These numbers are FROZEN and
will not be updated, and the app says so.

Run:  python scripts/load_ejscreen.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.config import RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows

COLS = {"P_DEMOGIDX_2": "pct_demog_index", "P_DEMOGIDX_5": "pct_supp_demog_index",
        "P_PM25": "pct_pm25", "P_OZONE": "pct_ozone", "P_DSLPM": "pct_diesel_pm",
        "P_PTRAF": "pct_traffic", "P_NO2": "pct_no2", "P_D2_PM25": "pct_ej_pm25"}
d = pd.read_csv(RAW_DIR / SOURCES["ejscreen"]["file"], usecols=["ID", *COLS], dtype={"ID": str},
                encoding="utf-8-sig")
d = d.rename(columns={"ID": "geoid", **COLS})
d["geoid"] = d["geoid"].str.zfill(11)
for c in COLS.values():
    d[c] = pd.to_numeric(d[c], errors="coerce").round(1)
d = d.astype(object).where(d.notna(), None)
n = replace_rows(get_engine(), "ej_tracts", d)
print(f"ej_tracts: {n} tracts")
