"""Save balancing-authority (BA) outlines for the water-factor pin lookup.

Why: Berkeley Lab's water factors are per BA (the grid operator that balances
supply and demand, e.g. PJM). Looking up the BA under the pin directly is more
accurate than averaging all BAs in a big eGRID region. Example: Ashburn, VA is
in PJM (about 2 L/kWh) but in eGRID region SRVC, whose average includes Duke
Energy's reservoir-heavy fleet (about 10 L/kWh).

Plain terms: take Electricity Maps' world map, keep U.S. zones, turn names
like "US-MIDA-PJM" into the EIA code "PJM", and save as a GeoPackage.
The zones do not overlap, so each pin gets exactly one BA.

License note: the source file is AGPL-3.0. Using it is fine for research and
an open-source app; if the app is published, publish its source too.

Run:  python scripts/load_ba_boundaries.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import geopandas as gpd
from simulator.config import RAW_DIR, BOUNDARY_DIR, SOURCES

g = gpd.read_file(RAW_DIR / SOURCES["ba_zones"]["file"])
us = g[g["zoneName"].str.startswith("US-") & ~g["zoneName"].isin(["US-AK", "US-HI", "US-AK-SEAPA"])].copy()
us["ba_code"] = us["zoneName"].str.split("-").str[-1]
us = us[["ba_code", "zoneName", "geometry"]].to_crs(4326)
BOUNDARY_DIR.mkdir(parents=True, exist_ok=True)
out = BOUNDARY_DIR / "ba_zones_us.gpkg"
us.to_file(out, driver="GPKG")
print(f"boundaries: {len(us)} balancing authorities -> {out.name}")
