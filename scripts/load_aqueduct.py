"""Step 4: load WRI Aqueduct 4.0 baseline water stress into MySQL.

What it does, in plain terms:
1. Opens the Aqueduct 4.0 download (a zip with CSV tables and a map
   "geodatabase"). Baseline water stress (BWS) = how much water people already
   withdraw compared with how much is renewably available, per river basin.
2. Keeps only basins that touch the United States (WRI tags each sub-area with
   a country code, gid_0 = "USA").
3. Stores, per basin: the annual BWS raw ratio, score (0-5), category and label,
   plus the 12 monthly scores (needed later for seasonal cooling, factor 4).
4. Builds US state outlines from the same file (Aqueduct tags each sub-area
   with its GADM state, so merging sub-areas by state gives state shapes).
   The app needs the state to look up the EIA electricity price.
5. Saves the basin outlines to data/boundaries/aqueduct_basins_us.gpkg so the
   app can find which basin a dropped pin falls in.

Basin id = pfaf_id, the HydroBASINS level-6 Pfafstetter code that Aqueduct
uses for water stress. Aqueduct writes -9999 for "no data"; we store NULL.

License: CC BY 4.0. Required attribution: "Source: WRI Aqueduct, accessed on
<date>" (date is recorded in data/raw/download_log.json).
Source: Kuzma et al. 2023, Aqueduct 4.0 technical note,
https://doi.org/10.46830/writn.23.00061

Run:  python scripts/load_aqueduct.py
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import geopandas as gpd
import numpy as np
import pandas as pd
from simulator.config import RAW_DIR, BOUNDARY_DIR, SOURCES
from simulator.db import get_engine, replace_rows

SRC = SOURCES["aqueduct"]
ZIP = RAW_DIR / SRC["file"]


STATE_ABBR = dict(zip(
    ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut",
     "Delaware", "District of Columbia", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois",
     "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts",
     "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada",
     "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota",
     "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina",
     "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington",
     "West Virginia", "Wisconsin", "Wyoming"],
    ["AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN",
     "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
     "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT",
     "VT", "VA", "WA", "WV", "WI", "WY"]))


def member(z: zipfile.ZipFile, suffix: str) -> str:
    return next(n for n in z.namelist() if n.endswith(suffix))


def main() -> None:
    log = json.loads((RAW_DIR / "download_log.json").read_text())
    accessed = log.get("aqueduct", {}).get("accessed", "unknown date")
    source = f"Source: WRI Aqueduct 4.0 (CC BY 4.0), accessed on {accessed}"

    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ZIP) as z:
        # ---- annual table: one row per sub-area; BWS is the same for every
        #      sub-area in a basin, so keep one row per pfaf_id ----
        with z.open(member(z, "baseline_annual_y2023m07d05.csv")) as f:
            ann = pd.read_csv(f, usecols=["pfaf_id", "gid_0", "bws_raw", "bws_score",
                                         "bws_cat", "bws_label"])
        us_ids = set(ann.loc[(ann["gid_0"] == "USA") & (ann["pfaf_id"] > 0), "pfaf_id"])
        ann = ann[ann["pfaf_id"].isin(us_ids)].drop(columns="gid_0").drop_duplicates("pfaf_id")

        # ---- monthly layer (has geometry, one feature per basin) ----
        gdb_files = [n for n in z.namelist() if ".gdb/" in n]
        z.extractall(tmp, members=gdb_files)
        gdb = next(Path(tmp).rglob("*.gdb"))
        cols = ["pfaf_id"] + [f"bws_{m:02d}_score" for m in range(1, 13)]
        mon = gpd.read_file(gdb, layer="baseline_monthly", columns=cols)
        sub = gpd.read_file(gdb, layer="baseline_annual", columns=["gid_0", "name_1"],
                            where="gid_0='USA'")
    mon = mon[mon["pfaf_id"].isin(us_ids)].drop_duplicates("pfaf_id")

    df = ann.merge(pd.DataFrame(mon.drop(columns="geometry")), on="pfaf_id", how="left")
    df = df.rename(columns={"pfaf_id": "basin_id",
                            **{f"bws_{m:02d}_score": f"bws_m{m:02d}" for m in range(1, 13)}})
    num = df.columns.drop(["basin_id", "bws_label"])
    df[num] = df[num].mask(df[num] <= -9999)          # -9999 -> NULL
    df = df.replace({np.nan: None})
    df["source"] = source
    eng = get_engine()
    n = replace_rows(eng, "water_basins", df)
    print(f"water_basins: {n} US basins")

    # ---- boundaries for pin lookup ----
    shapes = mon[["pfaf_id", "geometry"]].rename(columns={"pfaf_id": "basin_id"})
    shapes["geometry"] = shapes.geometry.simplify(0.005, preserve_topology=True)
    BOUNDARY_DIR.mkdir(parents=True, exist_ok=True)
    out = BOUNDARY_DIR / "aqueduct_basins_us.gpkg"
    shapes.to_file(out, driver="GPKG")
    states = sub.dissolve(by="name_1").reset_index().rename(columns={"name_1": "state_name"})
    states["state"] = states["state_name"].map(STATE_ABBR)
    states["geometry"] = states.geometry.simplify(0.005, preserve_topology=True)
    states[["state", "state_name", "geometry"]].to_file(BOUNDARY_DIR / "us_states.gpkg", driver="GPKG")
    print(f"boundaries: {len(states)} states -> us_states.gpkg")
    print(f"boundaries: {len(shapes)} basins -> {out.name} ({out.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
