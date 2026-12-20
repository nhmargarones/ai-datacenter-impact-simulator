"""Step 1: create the MySQL database and all empty tables.

Run:  python scripts/create_schema.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import inspect
from simulator.db import ensure_database, create_schema, get_engine

ensure_database()
engine = get_engine()
create_schema(engine)
print("Tables:", ", ".join(sorted(inspect(engine).get_table_names())))
