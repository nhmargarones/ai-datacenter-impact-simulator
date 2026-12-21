"""Build the database from the original sources: schema -> download -> load -> summary.

Run:  python scripts/build_database.py
"""
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
for step in ["create_schema", "download_data", "load_egrid", "load_aqueduct", "load_ba_boundaries",
             "load_water_factors", "load_prices", "load_census", "load_ejscreen", "load_candidate_sites", "load_ba_load", "check_tables"]:
    print(f"\n=== {step} ===")
    runpy.run_path(str(HERE / f"{step}.py"), run_name="__main__")
