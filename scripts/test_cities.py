"""Phase 1b checkpoint: run factors 1-3 for the four test cities.

1. Re-does the brief's sanity check with its own inputs (utilization 0.80,
   PUE 1.52, WUE 0.36, 800 lb/MWh) to prove the formulas are right.
2. Looks up Seattle, Phoenix, Chicago and Northern Virginia and prints
   100 MW results with the current defaults.
"""
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.factors import compute, DEFAULTS, L_PER_GALLON
from simulator.lookup import lookup

# ---- 1. sanity check from the brief ----
fake = SimpleNamespace(co2e_lb_per_mwh=800, nox_lb_per_mwh=None, so2_lb_per_mwh=None,
                       ewif_l_per_kwh=None, ewif_no_hydro_l_per_kwh=None, price_cents_per_kwh=None)
r = compute(100, fake, utilization=0.80, pue=1.52, wue=0.36)
checks = [("total MWh", r.total_mwh, 1.07e6), ("on-site water L", r.onsite_water_l, 252e6),
          ("CO2e t", r.co2e_tonnes, 387_000)]
for name, got, want in checks:
    ok = abs(got - want) / want < 0.01
    print(f"sanity {name:16s} got {got:,.0f}  brief ~{want:,.0f}  {'PASS' if ok else 'FAIL'}")
    assert ok

# ---- 2. four test cities ----
CITIES = {  # city-hall / Ashburn coordinates
    "Seattle, WA": (47.6062, -122.3321),
    "Phoenix, AZ": (33.4484, -112.0740),
    "Chicago, IL": (41.8781, -87.6298),
    "Ashburn, VA (N. Virginia)": (39.0438, -77.4874),
}
rows = []
for city, (lat, lon) in CITIES.items():
    s = lookup(lat, lon)
    r = compute(100, s)
    rows.append({
        "city": city, "grid": s.subregion_code, "BA": s.ba_code, "L/kWh": s.ewif_l_per_kwh, "state": s.state,
        "water stress": s.bws_label,
        "total GWh": r.total_mwh / 1e3,
        "cost $M": r.cost_usd / 1e6 if r.cost_usd else None,
        "CO2e kt": r.co2e_tonnes / 1e3,
        "on-site Mgal": r.onsite_water_l / L_PER_GALLON / 1e6,
        "power-plant Mgal": r.offsite_water_l / L_PER_GALLON / 1e6,
        "power-plant Mgal (no hydro)": r.offsite_water_no_hydro_l / L_PER_GALLON / 1e6,
    })
print(f"\n100 MW IT, defaults {DEFAULTS}")
print(pd.DataFrame(rows).round(1).to_string(index=False))
