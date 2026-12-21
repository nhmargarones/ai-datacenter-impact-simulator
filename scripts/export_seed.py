"""Save every reference table to data/seed/*.csv.gz (run after build_database.py).

Run:  python scripts/export_seed.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from simulator.seed import export_seed

export_seed()
