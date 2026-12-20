"""Factor 4: seasonal cooling. Monthly water and electricity for the pin.

Plain terms:
1. Get the pin's typical monthly air temperature and relative humidity from
   NASA POWER (a free NASA weather/solar API; monthly climatology, i.e. a
   multi-year average for each calendar month).
2. Convert each month to wet-bulb temperature with Stull (2011). Wet-bulb is
   what an evaporative cooling tower "feels": the higher it is, the more water
   the tower evaporates per kWh.
3. Put each month's wet-bulb into a published cooling-tower curve (Sen Gupta,
   Hossen, Li, Ren & Islam 2024) to get a RELATIVE monthly pattern, then scale
   it so the year still averages to the user's annual WUE (default 0.36 L/kWh,
   LBNL 2024). The curve itself gives ~1.4-1.7 L/kWh because it assumes every
   watt goes through a cooling tower; we only borrow its shape. ASSUMPTION.
4. PUE is held constant through the year: no peer-reviewed PUE-vs-temperature
   equation was found (see assumptions-sources.md). ASSUMPTION.
5. Power-plant water per month uses Berkeley Lab's monthly factors for the
   same grid operator (table water_factors_monthly).

Sources:
- Stull, R. (2011) "Wet-Bulb Temperature from Relative Humidity and Air
  Temperature", J. Appl. Meteor. Climatol. 50(11):2267-2269.
- Sen Gupta, Hossen, Li, Ren, Islam (2024) "A Dataset for Research on Water
  Sustainability", ACM e-Energy '24, Eq. 2 (fixed-approach tower), L/kWh.
- NASA POWER climatology API, https://power.larc.nasa.gov/
"""
import calendar
import json
import math
from dataclasses import dataclass

import requests
from sqlalchemy import text

from .config import DATA_DIR
from .db import get_engine

CACHE = DATA_DIR / "cache" / "climate"
MONTHS = [calendar.month_abbr[m].upper() for m in range(1, 13)]   # JAN..DEC
DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # 365 days = 8,760 h, matching factor 1


def wet_bulb_stull_c(t_c: float, rh_pct: float) -> float:
    """Stull (2011), valid ~5-99% RH and -20..50 C. Inputs/outputs in C, RH in %."""
    return (t_c * math.atan(0.151977 * (rh_pct + 8.313659) ** 0.5)
            + math.atan(t_c + rh_pct) - math.atan(rh_pct - 1.676331)
            + 0.00391838 * rh_pct ** 1.5 * math.atan(0.023101 * rh_pct) - 4.686035)


def tower_wue_l_per_kwh(tw_f: float) -> float:
    """Sen Gupta et al. (2024) Eq. 2, fixed approach (5 F); valid Tw >= 30 F."""
    tw_f = max(tw_f, 30.0)
    return -0.0001896 * tw_f ** 2 + 0.03095 * tw_f + 0.4442


def monthly_climate(lat: float, lon: float) -> dict:
    """T2M (C) and RH2M (%) monthly climatology from NASA POWER, cached on disk."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"v2_{lat:.2f}_{lon:.2f}.json"
    if f.exists():
        return json.loads(f.read_text())
    r = requests.get("https://power.larc.nasa.gov/api/temporal/climatology/point",
                     params={"parameters": "T2M,RH2M,WS50M", "community": "RE",
                             "latitude": round(lat, 2), "longitude": round(lon, 2),
                             "format": "JSON"}, timeout=60)
    r.raise_for_status()
    p = r.json()["properties"]["parameter"]
    out = {"t_c": [p["T2M"][m] for m in MONTHS], "rh_pct": [p["RH2M"][m] for m in MONTHS],
           "ws50m_annual": p["WS50M"]["ANN"],
           "source": "NASA POWER climatology API, " + r.json()["header"].get("range", "")}
    f.write_text(json.dumps(out))
    return out


def monthly_water_factors(region_type: str, region_code: str, engine=None) -> list | None:
    engine = engine or get_engine()
    with engine.connect() as c:
        rows = c.execute(text("""SELECT month, ewif_l_per_kwh FROM water_factors_monthly
                                 WHERE region_type=:t AND region_code=:c ORDER BY month"""),
                         {"t": region_type, "c": region_code}).all()
    return [float(v) for _, v in rows] if len(rows) == 12 else None


@dataclass
class Month:
    month: int
    t_c: float
    rh_pct: float
    wet_bulb_c: float
    wue: float               # on-site L/kWh of IT energy this month
    pue: float
    it_mwh: float
    total_mwh: float
    onsite_water_l: float
    offsite_water_l: float | None
    bws_score: float | None  # Aqueduct monthly water stress (0-5)


def seasonal(site, it_mw: float, utilization: float, pue: float, wue_annual: float,
             climate: dict | None = None, engine=None) -> list[Month]:
    clim = climate or monthly_climate(site.lat, site.lon)
    tw_c = [wet_bulb_stull_c(t, rh) for t, rh in zip(clim["t_c"], clim["rh_pct"])]
    curve = [tower_wue_l_per_kwh(tw * 9 / 5 + 32) for tw in tw_c]
    # day-weighted mean, so that sum over months of (IT kWh x WUE) = annual IT kWh x annual WUE
    mean = sum(c * d for c, d in zip(curve, DAYS)) / sum(DAYS)
    wue_m = [wue_annual * c / mean for c in curve]

    region = ((site.water_factor_basis, site.ba_code) if site.water_factor_basis == "balancing_authority"
              else ("egrid_subregion", site.subregion_code))
    ewif_m = monthly_water_factors(*region, engine=engine) if region[1] else None

    out = []
    for i in range(12):
        it = it_mw * utilization * 24 * DAYS[i]     # MWh this month
        tot = it * pue
        out.append(Month(
            month=i + 1, t_c=clim["t_c"][i], rh_pct=clim["rh_pct"][i], wet_bulb_c=tw_c[i],
            wue=wue_m[i], pue=pue, it_mwh=it, total_mwh=tot,
            onsite_water_l=it * 1000 * wue_m[i],
            offsite_water_l=tot * 1000 * ewif_m[i] if ewif_m else None,
            bws_score=(site.bws_monthly or [None] * 12)[i],
        ))
    return out
