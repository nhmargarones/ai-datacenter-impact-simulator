"""Community profile data: census tracts with population and median household income.

Plain terms: the Census Bureau publishes, for every census tract (a
neighborhood of ~4,000 people), its population and median household income
(American Community Survey, 2020-2024 5-year estimates), and separately a
"Gazetteer" file with one representative point per tract. We join the two by
tract id (GEOID) and store ~85,000 rows. The app then adds up tracts whose
point lies within 10 or 25 miles of the pin.

Sources: U.S. Census Bureau ACS 2020-2024 5-year tables B01003 and B19013
(table-based summary file); 2024 Gazetteer tract file.
Run:  python scripts/load_census.py
"""
import json
import sys
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.config import DATA_DIR, RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows


def acs(key: str, col: str) -> pd.Series:
    d = pd.read_csv(RAW_DIR / SOURCES[key]["file"], sep="|", dtype=str)
    d = d[d["GEO_ID"].str.startswith("1400000US")]
    v = pd.to_numeric(d[col], errors="coerce")
    v = v.where(v >= 0)                # negative codes = suppressed / not available
    return pd.Series(v.values, index=d["GEO_ID"].str[9:])


def gazetteer(key: str) -> pd.DataFrame:
    with zipfile.ZipFile(RAW_DIR / SOURCES[key]["file"]) as z:
        with z.open(z.namelist()[0]) as f:
            g = pd.read_csv(f, sep="\t", dtype={"GEOID": str})
    g.columns = [c.strip() for c in g.columns]
    return g


if __name__ == "__main__":
    g = gazetteer("gaz_tracts")
    df = pd.DataFrame({"geoid": g["GEOID"], "state": g["USPS"],
                       "lat": g["INTPTLAT"], "lon": g["INTPTLONG"]})
    df["population"] = df["geoid"].map(acs("acs_pop", "B01003_E001"))
    df["median_hh_income"] = df["geoid"].map(acs("acs_income", "B19013_E001"))
    missing = df["population"].isna().sum()
    df = df.astype({"population": "Int64", "median_hh_income": "Int64"})
    n = replace_rows(get_engine(), "census_tracts", df.astype(object).where(df.notna(), None))
    print(f"census_tracts: {n} rows ({missing} without ACS population)")
    # national median household income, for context in the app
    inc = pd.read_csv(RAW_DIR / SOURCES["acs_income"]["file"], sep="|", dtype=str)
    us = int(inc.loc[inc["GEO_ID"] == "0100000US", "B19013_E001"].iloc[0])
    ref = DATA_DIR / "reference.json"
    d = json.loads(ref.read_text()) if ref.exists() else {}
    d["us_median_hh_income"] = {"value": us, "source": SOURCES["acs_income"]["citation"]}
    ref.write_text(json.dumps(d, indent=2))
    print(f"U.S. median household income: ${us:,}")
