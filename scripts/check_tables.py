"""Print row counts and a few rows from each table to eyeball after a load."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from sqlalchemy import text
from simulator.db import get_engine

eng = get_engine()
with eng.connect() as c:
    for t in ["grid_subregions", "subregion_ba_mix", "water_basins", "water_factors",
              "water_factors_monthly", "electricity_prices"]:
        print(f"{t:24s} {c.execute(text(f'SELECT COUNT(*) FROM {t}')).scalar():>6} rows")
    print()
    print(pd.read_sql(text("""
        SELECT g.subregion_code AS code, g.name, g.co2e_lb_per_mwh AS co2e_lb_mwh,
               g.renewable_pct AS renew_pct, w.ewif_l_per_kwh AS water_l_kwh,
               w.ewif_no_hydro_l_per_kwh AS water_no_hydro, w.coverage_pct AS cov
        FROM grid_subregions g LEFT JOIN water_factors w
          ON w.region_type='egrid_subregion' AND w.region_code=g.subregion_code
        ORDER BY g.subregion_code"""), c).to_string(index=False))
