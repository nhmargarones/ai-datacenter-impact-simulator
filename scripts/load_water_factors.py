"""Step 5: load Berkeley Lab "Water IMPACT" water factors into MySQL.

What it does, in plain terms:
1. Reads the hourly 2022 file: for every balancing authority (BA) and every
   hour, how many liters of water were consumed per kWh of electricity used
   there (it follows imports, so it is consumption-based, not just local plants).
2. Turns 8,760 hourly values into one annual value per BA, weighting each hour
   by how much electricity was used in that hour (a plain average would let a
   quiet 3 AM count as much as a busy afternoon). Same for each month.
3. Our pin lookup lands in an eGRID subregion, not a BA, so for each subregion
   we take a generation-weighted average of its BAs' factors, using the BA mix
   from eGRID plant data (table subregion_ba_mix, built by load_egrid.py).

Units: the source is in m3/MWh, which equals L/kWh, so no conversion.
Columns used (from the source notebook Water_IMPACT-Script_v1.1):
  wci_primary  consumption intensity, hydro reservoir evaporation counted for
               reservoirs whose primary purpose is hydropower (Grubert data)
  wci_zero     consumption intensity with hydro evaporation set to zero
  wwi          withdrawal intensity
  elec_cons    electricity consumed in that BA-hour (MWh)

Source: Siddik, Shehabi, Rao & Marston (2024), Water Resources Research
60(12) e2024WR038350; data on HydroShare (CC BY 4.0).

Run:  python scripts/load_water_factors.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from sqlalchemy import text
from simulator.config import RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows

SRC = SOURCES["water_impact"]
COLS = {"wci_primary": "ewif_l_per_kwh",
        "wci_zero": "ewif_no_hydro_l_per_kwh",
        "wwi": "withdrawal_l_per_kwh"}


def weighted(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Electricity-weighted average of each intensity column within groups."""
    d = df.copy()
    w = d["elec_cons"]
    for c in COLS:
        d[c + "_w"] = d[c] * w
    g = d.groupby(keys)
    out = pd.DataFrame({COLS[c]: g[c + "_w"].sum() / g["elec_cons"].sum() for c in COLS})
    return out.reset_index()


def main() -> None:
    raw = pd.read_csv(RAW_DIR / SRC["file"],
                      usecols=["balancing_authority", "date", "elec_cons", *COLS])
    raw = raw.dropna(subset=["elec_cons", "wci_primary"])
    raw = raw[raw["elec_cons"] > 0]
    raw["month"] = pd.to_datetime(raw["date"], format="%m/%d/%Y %I:%M:%S %p").dt.month

    eng = get_engine()

    # ---- balancing authority, annual ----
    ba = weighted(raw, ["balancing_authority"]).rename(columns={"balancing_authority": "region_code"})
    ba.insert(0, "region_type", "balancing_authority")
    ba["coverage_pct"] = None
    ba["data_year"] = SRC["year"]
    ba["source"] = SRC["citation"]

    # ---- eGRID subregion, annual: weight BA factors by the subregion's BA mix ----
    with eng.connect() as c:
        mix = pd.read_sql(text("SELECT subregion_code, ba_code, gen_share FROM subregion_ba_mix"), c)
    m = mix.merge(ba, left_on="ba_code", right_on="region_code", how="left")
    rows = []
    for sub, g in m.groupby("subregion_code"):
        have = g.dropna(subset=["ewif_l_per_kwh"])
        cov = have["gen_share"].sum()
        row = {"region_type": "egrid_subregion", "region_code": sub,
               "coverage_pct": round(cov * 100, 2), "data_year": SRC["year"],
               "source": "Derived: Water IMPACT BA factors weighted by eGRID2023 plant generation (subregion_ba_mix)"}
        for col in COLS.values():
            row[col] = (have[col] * have["gen_share"]).sum() / cov if cov > 0 else None
        rows.append(row)
    sub_df = pd.DataFrame(rows)

    replace_rows(eng, "water_factors", pd.concat([ba, sub_df], ignore_index=True))
    print(f"water_factors: {len(ba)} BAs + {len(sub_df)} subregions")
    low = sub_df[sub_df["coverage_pct"] < 80]
    if len(low):
        print("  note: low BA coverage (factor is from fewer plants):")
        print(low[["region_code", "coverage_pct"]].to_string(index=False))

    # ---- monthly, for factor 4 ----
    bam = weighted(raw, ["balancing_authority", "month"]).rename(columns={"balancing_authority": "region_code"})
    mm = mix.merge(bam, left_on="ba_code", right_on="region_code").dropna(subset=["ewif_l_per_kwh"])
    mm["x"] = mm["ewif_l_per_kwh"] * mm["gen_share"]
    subm = (mm.groupby(["subregion_code", "month"])
              .apply(lambda g: g["x"].sum() / g["gen_share"].sum(), include_groups=False)
              .rename("ewif_l_per_kwh").reset_index()
              .rename(columns={"subregion_code": "region_code"}))
    subm.insert(0, "region_type", "egrid_subregion")
    bam = bam[["region_code", "month", "ewif_l_per_kwh"]]
    bam.insert(0, "region_type", "balancing_authority")
    n = replace_rows(eng, "water_factors_monthly", pd.concat([bam, subm], ignore_index=True))
    print(f"water_factors_monthly: {n} rows")


if __name__ == "__main__":
    main()
