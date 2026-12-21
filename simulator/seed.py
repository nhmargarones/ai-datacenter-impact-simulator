"""Seed data: a compressed copy of every reference table, kept in data/seed/.

Plain terms: building the database from scratch means downloading ~570 MB of
raw files (scripts/build_database.py). For the online app that is too slow, so the
finished tables are saved here as small .csv.gz files (scripts/export_seed.py)
and loaded straight into an empty database (scripts/load_seed.py, or
automatically the first time the online app starts).

The numbers are identical to a fresh build; only the packaging differs.
"""
import pandas as pd
from sqlalchemy import inspect, text

from .config import DATA_DIR
from .db import create_schema, ensure_database, get_engine

SEED_DIR = DATA_DIR / "seed"

# Reference tables in load order (parents before children, for foreign keys).
# scenarios / results / monthly_results hold users' saved runs and are not seeded.
SEED_TABLES = ["grid_subregions", "subregion_ba_mix", "water_basins", "water_factors",
               "water_factors_monthly", "electricity_prices", "candidate_sites",
               "census_tracts", "ba_load", "ej_tracts"]

# columns that look numeric but are codes (leading zeros matter)
TEXT_COLUMNS = {"geoid": str, "state": str, "ba_code": str, "subregion_code": str}


def export_seed(engine=None) -> None:
    engine = engine or get_engine()
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    with engine.connect() as c:
        for t in SEED_TABLES:
            df = pd.read_sql(text(f"SELECT * FROM {t}"), c)
            df.to_csv(SEED_DIR / f"{t}.csv.gz", index=False, compression="gzip")
            print(f"{t}: {len(df):,} rows")


def is_seeded(engine=None) -> bool:
    """True when every reference table exists and has rows."""
    engine = engine or get_engine()
    names = set(inspect(engine).get_table_names())
    if not set(SEED_TABLES) <= names:
        return False
    with engine.connect() as c:
        return all(c.execute(text(f"SELECT 1 FROM {t} LIMIT 1")).first() for t in SEED_TABLES)


def load_seed(engine=None, create_db: bool = True) -> None:
    """Create the tables if needed, then (re)load every reference table."""
    if create_db:
        ensure_database()
    engine = engine or get_engine()
    create_schema(engine)
    # clear children first, then load parents first; one table per transaction
    # so no single transaction gets too large for a free-tier cloud database
    for t in reversed(SEED_TABLES):
        with engine.begin() as c:
            c.execute(text(f"DELETE FROM {t}"))
    for t in SEED_TABLES:
        df = pd.read_csv(SEED_DIR / f"{t}.csv.gz", dtype=TEXT_COLUMNS)
        for start in range(0, len(df), 5000):
            with engine.begin() as c:
                df.iloc[start:start + 5000].to_sql(t, c, if_exists="append", index=False,
                                                    method="multi", chunksize=1000)
        print(f"{t}: {len(df):,} rows")
