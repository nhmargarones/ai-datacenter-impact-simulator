"""Factor 6: community profile around the pin (a profile, not a single score).

Population within 10 and 25 miles: add up census tracts whose Gazetteer point
is within that distance (great-circle "haversine" distance). Income: the
population-weighted average of the tracts' median household incomes within 10
miles. That is an APPROXIMATION of the area's median (a true combined median
needs the full income distribution), so the app labels it that way.

Other parts of the profile come from other factors: water stress (Aqueduct),
NOx/SO2 (factor 2) and peak-load share (factor 1, needs EIA key, pending).
Environmental burden: archived EJScreen 2.3 (2024 data, frozen) national
percentiles, population-weighted across tracts within 10 miles.
"""
import json
import math

import pandas as pd
from sqlalchemy import text

from .config import DATA_DIR
from .db import get_engine

EARTH_RADIUS_MI = 3_958.8
EJ_FIELDS = {"pct_demog_index": "Demographic index (low income + people of color)",
             "pct_supp_demog_index": "Supplemental demographic index",
             "pct_pm25": "Fine particles (PM2.5)", "pct_ozone": "Ozone",
             "pct_diesel_pm": "Diesel particulate matter", "pct_no2": "Nitrogen dioxide (NO2)",
             "pct_traffic": "Traffic proximity", "pct_ej_pm25": "EJ index for PM2.5"}


def _haversine_mi(lat1, lon1, lat2, lon2):
    p1, p2 = map(math.radians, (lat1, lat2))
    dphi, dlmb = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def profile(lat: float, lon: float, engine=None) -> dict:
    engine = engine or get_engine()
    dlat = 25 / 69.0
    dlon = 25 / (69.0 * max(math.cos(math.radians(lat)), 0.1))
    with engine.connect() as c:
        t = pd.read_sql(text("""SELECT c.lat, c.lon, c.population, c.median_hh_income, e.*
                                FROM census_tracts c LEFT JOIN ej_tracts e USING (geoid)
                                WHERE c.lat BETWEEN :a AND :b AND c.lon BETWEEN :c AND :d"""), c,
                        params={"a": lat - dlat, "b": lat + dlat, "c": lon - dlon, "d": lon + dlon})
    t = t.drop(columns=["geoid"]).astype(float)
    t["mi"] = [_haversine_mi(lat, lon, a, o) for a, o in zip(t["lat"], t["lon"])]
    in10, in25 = t[t["mi"] <= 10], t[t["mi"] <= 25]
    inc = in10.dropna(subset=["median_hh_income", "population"])
    inc = inc[inc["population"] > 0]
    ej = {}
    for col in EJ_FIELDS:
        v = in10.dropna(subset=[col, "population"])
        ej[col] = (float((v[col] * v["population"]).sum() / v["population"].sum())
                   if len(v) and v["population"].sum() > 0 else None)
    ref = json.loads((DATA_DIR / "reference.json").read_text())
    return {
        "pop_10mi": int(in10["population"].sum()),
        "pop_25mi": int(in25["population"].sum()),
        "income_10mi_approx": (float((inc["median_hh_income"] * inc["population"]).sum()
                                     / inc["population"].sum()) if len(inc) else None),
        "us_median_hh_income": ref["us_median_hh_income"]["value"],
        "tracts_10mi": len(in10),
        "ej_percentiles_10mi": ej,
        "source": "U.S. Census Bureau ACS 2020-2024 5-year (B01003, B19013); 2024 Gazetteer tract points",
    }
