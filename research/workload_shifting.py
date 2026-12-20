"""Phase 3c: how much could moving flexible AI work between sites save?

Setup (plain terms): four 100 MW (IT) data centers, one each in Seattle,
Phoenix, Chicago and Northern Virginia, each normally running at 75% (EPRI
2026 load factor). A fraction f of the total work is "flexible" (e.g. batch
training jobs that can run anywhere). Every hour we send that flexible work
to the sites with the lowest intensity that hour, up to each site's 100 MW
limit. The rest stays where it is. We compare a year of carbon and power-plant
water against never moving anything.

Hourly data: Berkeley Lab Water IMPACT 2022 v1.1 (consumption-based hourly
carbon intensity `ci`, kg CO2e/kWh, and water intensity `wci_primary`, L/kWh,
per grid operator). Grid operators: Seattle = SCL (Seattle City Light),
Phoenix = SRP, Chicago = PJM, N. Virginia = PJM. Chicago and N. Virginia are
both in PJM at this resolution, so they behave identically here. LIMITATION.

Each hour is a small linear program (minimize intensity x load subject to
site caps); filling the cheapest site first is its exact solution.
Scope: grid-side (scope 2) carbon and power-plant water only; on-site cooling
water is held constant. This repeats a well-studied question (Google
carbon-intelligent computing; UC Riverside / Caltech equity-aware geographic
load balancing; WaterWise) for these four sites; it is not a new method.

Run:  python research/workload_shifting.py
Out:  research/workload_shifting_results.csv and .md
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
from simulator.config import RAW_DIR, SOURCES

SITES = {"Seattle": "SCL", "Phoenix": "SRP", "Chicago": "PJM", "N. Virginia": "PJM"}
IT_MW, UTIL, PUE = 100.0, 0.75, 1.52      # EPRI 2026; Uptime 2026
FLEX = [0.0, 0.1, 0.2, 0.3]
OUT = Path(__file__).resolve().parent

raw = pd.read_csv(RAW_DIR / SOURCES["water_impact"]["file"],
                  usecols=["balancing_authority", "date", "ci", "wci_primary", "wci_zero"])
raw = raw[raw["balancing_authority"].isin(set(SITES.values()))]
raw["date"] = pd.to_datetime(raw["date"], format="%m/%d/%Y %I:%M:%S %p")
ci = raw.pivot_table(index="date", columns="balancing_authority", values="ci")
wi = raw.pivot_table(index="date", columns="balancing_authority", values="wci_primary")
wz = raw.pivot_table(index="date", columns="balancing_authority", values="wci_zero")
hours = ci.dropna().index.intersection(wi.dropna().index).intersection(wz.dropna().index)
names = list(SITES)
C = np.column_stack([ci.loc[hours, SITES[n]] for n in names])   # kg/kWh
W = np.column_stack([wi.loc[hours, SITES[n]] for n in names])   # L/kWh
WZ = np.column_stack([wz.loc[hours, SITES[n]] for n in names])


def dispatch(intensity: np.ndarray, flex: float) -> np.ndarray:
    """IT MW at each site each hour."""
    base = IT_MW * UTIL * (1 - flex)
    pool = IT_MW * UTIL * flex * len(names)
    load = np.full(intensity.shape, base)
    for h in range(len(intensity)):
        left = pool
        for i in np.argsort(intensity[h]):            # cleanest site first
            add = min(IT_MW - load[h, i], left)
            load[h, i] += add
            left -= add
    return load


rows = []
for f in FLEX:
    for goal, inten in [("carbon-aware", C), ("water-aware", W), ("water-aware (no hydro)", WZ)]:
        load = dispatch(inten, f)
        kwh = load * PUE * 1000                          # facility kWh each hour
        rows.append({"flexible_share": f, "strategy": goal if f else "no shifting",
                     "co2e_kt": (kwh * C).sum() / 1e6, "water_ML": (kwh * W).sum() / 1e6,
                     "water_no_hydro_ML": (kwh * WZ).sum() / 1e6,
                     **{f"{n}_avg_MW": load[:, i].mean() for i, n in enumerate(names)}})
        if f == 0:
            break
df = pd.DataFrame(rows)
base = df.iloc[0]
for k in ("co2e_kt", "water_ML", "water_no_hydro_ML"):
    df[k + "_vs_base_pct"] = (df[k] / base[k] - 1) * 100
df.round(2).to_csv(OUT / "workload_shifting_results.csv", index=False)

annual = pd.DataFrame({"grid operator": [SITES[n] for n in names],
                       "avg kg CO2e/kWh": C.mean(0), "avg L/kWh": W.mean(0),
                       "avg L/kWh (no hydro)": WZ.mean(0)}, index=names)
best = df[df.flexible_share == 0.2]
md = ["# Workload-shifting comparison (Phase 3c)", "",
      f"Four 100 MW sites at 75% utilization, PUE 1.52, {len(hours):,} hours of 2022 data "
      "(Berkeley Lab Water IMPACT v1.1). Grid-side carbon and power-plant water only.", "",
      "## Hourly-average intensities", "", annual.round(3).to_markdown(), "",
      "## Results", "", df.round(1).drop(columns=[c for c in df if c.endswith("_avg_MW")]).to_markdown(index=False), "",
      "## Where the flexible work goes (average IT MW, 20% flexible)", "",
      best[["strategy"] + [c for c in df if c.endswith("_avg_MW")]].round(1).to_markdown(index=False), "",
      "Limitations: Chicago and N. Virginia share the PJM grid-operator data; on-site cooling water held "
      "constant; no network latency or job-deadline limits; 2022 grid mix."]
(OUT / "workload_shifting_results.md").write_text("\n".join(md))
print("\n".join(md))
