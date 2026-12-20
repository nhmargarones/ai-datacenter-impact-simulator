"""Step 6: load average industrial electricity price by state (for factor 1 cost).

Plain terms: EIA's Form 861 table lists, for every state and year, revenue,
sales and the average price (cents per kWh) by customer type. A large data
center usually buys power as an "industrial" customer, so we keep that column
for the newest year in the file. ASSUMPTION to flag in the app: real data
center contracts are negotiated and can differ a lot from this average.

Source: U.S. EIA Form EIA-861, https://www.eia.gov/electricity/data/state/
Run:  python scripts/load_prices.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.config import RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows

SRC = SOURCES["eia_prices"]

# 3 header rows: sector / measure / unit. Industrial price is column 13.
raw = pd.read_excel(RAW_DIR / SRC["file"], sheet_name="Total Electric Industry",
                    header=None, skiprows=3)
df = pd.DataFrame({"year": pd.to_numeric(raw[0], errors="coerce"),
                   "state": raw[1].astype(str).str.strip(),
                   "industrial_cents_per_kwh": pd.to_numeric(raw[13], errors="coerce")})
df = df.dropna()
df = df[df["state"].str.fullmatch(r"[A-Z]{2}") & (df["state"] != "US")]
latest = int(df["year"].max())
df = df[df["year"] == latest].drop_duplicates("state")
df["year"] = latest
df["source"] = f"{SRC['citation']}, {latest}"
n = replace_rows(get_engine(), "electricity_prices", df)
print(f"electricity_prices: {n} states, year {latest}")
