"""Fill an empty database from data/seed/ (no downloads needed, about a minute).

Run:  python scripts/load_seed.py
Uses the database address in SIM_DB_URL, e.g. a TiDB Cloud or local MySQL.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from simulator.seed import load_seed

load_seed()
print("Done.")
