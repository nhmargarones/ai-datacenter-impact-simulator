"""Grid strain data: each grid operator's (BA's) peak hourly demand.

Plain terms: EIA publishes every BA's demand for every hour (Form EIA-930).
We use EIA's own cleaned column "Demand (MW) (Adjusted)", take a full year
(2025), and store the highest hour (peak), the 99th-percentile hour and the
average. The app then shows the facility's average power draw as a share of
the BA's peak: a 150 MW facility in a 3,000 MW grid is 5% of peak, a big deal;
in PJM (~150,000 MW) it is 0.1%.

Source: U.S. EIA Hourly Electric Grid Monitor, six-month BALANCE files.
Run:  python scripts/load_ba_load.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.config import RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows

COL = "Demand (MW) (Adjusted)"
parts = [pd.read_csv(RAW_DIR / SOURCES[k]["file"], usecols=["Balancing Authority", COL],
                     thousands=",", low_memory=False) for k in ("eia930_h1", "eia930_h2")]
d = pd.concat(parts)
d[COL] = pd.to_numeric(d[COL], errors="coerce")
d = d[d[COL] > 0]
g = d.groupby("Balancing Authority")[COL]
df = pd.DataFrame({"peak_mw": g.max(), "p99_mw": g.quantile(0.99), "mean_mw": g.mean(),
                   "hours": g.count()}).reset_index().rename(columns={"Balancing Authority": "ba_code"})
df = df[df["hours"] >= 8000]          # need (nearly) a full year
df["year"] = 2025
df["source"] = SOURCES["eia930_h1"]["citation"] + ", Demand (MW) (Adjusted)"
n = replace_rows(get_engine(), "ba_load", df.round(1))
print(f"ba_load: {n} balancing authorities")
print(df[df.ba_code.isin(["PJM", "SCL", "SRP", "AZPS", "ERCO", "BPAT", "MISO"])][["ba_code", "peak_mw", "p99_mw", "mean_mw"]].to_string(index=False))
