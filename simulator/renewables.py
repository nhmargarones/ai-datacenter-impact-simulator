"""Factor 5: renewable energy availability.

Grid side: share of the local grid's generation from renewables (eGRID2023
resource mix, already in grid_subregions).

Site side, solar: NLR (formerly NREL) PVWatts v8 API gives the annual capacity
factor of a solar farm at the pin from NSRDB typical-year weather. We assume
a utility-scale single-axis tracking array (array_type=2), standard modules,
tilt 0, azimuth 180, and PVWatts' default 14% system losses and 1.2 DC/AC
ratio. ASSUMPTIONS, chosen because single-axis tracking is the dominant
utility-scale U.S. design. Solar needed to match the facility's annual energy:
    MW_dc = total MWh / (capacity factor x 8,760)
(annual energy matching only; it does not cover nights or storage).

Site side, wind: mean wind speed at 50 m from NASA POWER, shown as a resource
indicator. Converting it to MW needs a turbine power curve and NLR's Wind
Toolkit, which is not built yet.

API key: set NLR_API_KEY (free at developer.nlr.gov). Without it the
rate-limited DEMO_KEY is used.
"""
import json
import os

import requests

from .config import DATA_DIR, NLR_API_KEY

CACHE = DATA_DIR / "cache" / "pvwatts"


def solar_capacity_factor(lat: float, lon: float) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{lat:.2f}_{lon:.2f}.json"
    if f.exists():
        return json.loads(f.read_text())
    r = requests.get("https://developer.nlr.gov/api/pvwatts/v8.json", timeout=60, params={
        "api_key": NLR_API_KEY or "DEMO_KEY",
        "lat": round(lat, 2), "lon": round(lon, 2), "system_capacity": 1000,
        "module_type": 0, "array_type": 2, "tilt": 0, "azimuth": 180, "losses": 14,
        "dataset": "nsrdb"})
    r.raise_for_status()
    d = r.json()
    if d.get("errors"):
        raise RuntimeError(d["errors"])
    out = {"capacity_factor_pct": d["outputs"]["capacity_factor"],
           "ac_monthly_mwh_per_mw": [v / 1000 for v in d["outputs"]["ac_monthly"]],
           "weather": d["station_info"]["weather_data_source"],
           "source": f"NLR PVWatts v{d.get('version')} (single-axis tracking, 14% losses)"}
    f.write_text(json.dumps(out))
    return out


def solar_mw_to_match(total_mwh: float, capacity_factor_pct: float) -> float:
    return total_mwh / (capacity_factor_pct / 100 * 8_760)


# Wind power classes at 50 m height, mean wind speed lower bounds in m/s.
# Source: Elliott et al. (1986), Wind Energy Resource Atlas of the United
# States, NREL/PNL, Table 1-1 (classes as used in NREL's 50 m wind maps).
WIND_CLASSES_50M = [(0.0, 1, "Poor"), (5.6, 2, "Marginal"), (6.4, 3, "Fair"),
                    (7.0, 4, "Good"), (7.5, 5, "Excellent"), (8.0, 6, "Outstanding"),
                    (8.8, 7, "Superb")]


def wind_class_50m(ws_m_s: float) -> tuple[int, str]:
    cls = WIND_CLASSES_50M[0]
    for row in WIND_CLASSES_50M:
        if ws_m_s >= row[0]:
            cls = row
    return cls[1], cls[2]
