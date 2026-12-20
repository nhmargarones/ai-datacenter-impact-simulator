"""Step 3: load EPA eGRID2023 into MySQL and save subregion map polygons.

What it does, in plain terms:
1. Reads the "SRL23" sheet (one row per eGRID subregion) of the eGRID Excel
   file and keeps the emission rates and renewable share we need.
2. Reads the "PLNT23" sheet (one row per power plant) and adds up each
   subregion's generation by balancing authority (BA). We need this to
   translate Berkeley Lab's BA-level water factors into subregion values.
3. Unzips the subregion shapefile, simplifies the outlines (the original is
   83 MB; the map only needs ~0.01 degree detail) and saves it as
   data/boundaries/egrid2023_subregions.gpkg for pin lookups.

Source: U.S. EPA eGRID2023 Rev 2 (June 2025), https://www.epa.gov/egrid
Field meanings come from the "Contents" sheet / eGRID Technical Guide.

Run:  python scripts/load_egrid.py
"""
import sys
import tempfile
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import geopandas as gpd
import pandas as pd
from simulator.config import RAW_DIR, BOUNDARY_DIR, SOURCES
from simulator.db import get_engine, replace_rows

SRC = SOURCES["egrid_data"]
YEAR = SRC["year"]
XLSX = RAW_DIR / SRC["file"]


def read_sheet(name: str) -> pd.DataFrame:
    # Row 0 = long descriptions, row 1 = short field codes (used as headers)
    return pd.read_excel(XLSX, sheet_name=name, header=1)


def load_subregions(engine) -> pd.DataFrame:
    s = read_sheet(f"SRL{YEAR % 100}")
    df = pd.DataFrame({
        "subregion_code": s["SUBRGN"],
        "name": s["SRNAME"],
        "co2e_lb_per_mwh": s["SRC2ERTA"],   # CO2-equivalent total output rate, lb/MWh
        "nox_lb_per_mwh": s["SRNOXRTA"],    # NOx total output rate, lb/MWh
        "so2_lb_per_mwh": s["SRSO2RTA"],    # SO2 total output rate, lb/MWh
        # eGRID stores shares as fractions (0.163); we store percent (16.3)
        "renewable_pct": s["SRTRPR"] * 100,
        "nonhydro_renewable_pct": s["SRTHPR"] * 100,
        "annual_gen_mwh": s["SRNGENAN"],
        "data_year": YEAR,
        "source": SRC["citation"],
    })
    df = df.dropna(subset=["subregion_code"])
    # child table first so the foreign key does not block the delete
    with engine.begin() as c:
        c.exec_driver_sql("DELETE FROM subregion_ba_mix")
    n = replace_rows(engine, "grid_subregions", df)
    print(f"grid_subregions: {n} rows")
    return df


def load_ba_mix(engine) -> pd.DataFrame:
    p = read_sheet(f"PLNT{YEAR % 100}")
    p = p[["SUBRGN", "BACODE", "PLNGENAN"]].dropna(subset=["SUBRGN", "BACODE"])
    p["PLNGENAN"] = pd.to_numeric(p["PLNGENAN"], errors="coerce").fillna(0).clip(lower=0)
    g = p.groupby(["SUBRGN", "BACODE"], as_index=False)["PLNGENAN"].sum()
    g = g[g["PLNGENAN"] > 0]
    g["gen_share"] = g["PLNGENAN"] / g.groupby("SUBRGN")["PLNGENAN"].transform("sum")
    df = g.rename(columns={"SUBRGN": "subregion_code", "BACODE": "ba_code",
                           "PLNGENAN": "gen_mwh"})
    df["data_year"] = YEAR
    n = replace_rows(engine, "subregion_ba_mix", df)
    print(f"subregion_ba_mix: {n} rows")
    return df


def save_boundaries() -> None:
    zpath = RAW_DIR / SOURCES["egrid_shapes"]["file"]
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(zpath).extractall(tmp)
        shp = next(Path(tmp).rglob("*.shp"))
        gdf = gpd.read_file(shp).to_crs(4326)
    code_col = next(c for c in gdf.columns if c.upper() in ("SUBRGN", "ZONE", "SUBREGION"))
    gdf = gdf[[code_col, "geometry"]].rename(columns={code_col: "subregion_code"})
    gdf["geometry"] = gdf.geometry.simplify(0.01, preserve_topology=True)
    BOUNDARY_DIR.mkdir(parents=True, exist_ok=True)
    out = BOUNDARY_DIR / "egrid2023_subregions.gpkg"
    gdf.to_file(out, driver="GPKG")
    print(f"boundaries: {len(gdf)} subregions -> {out.name} ({out.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    eng = get_engine()
    load_subregions(eng)
    load_ba_mix(eng)
    save_boundaries()
