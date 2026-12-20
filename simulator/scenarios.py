"""Save a run to MySQL (tables scenarios, results, monthly_results) and list saved runs.

Plain terms: when you press "Save scenario" in the app, the inputs, the pin's
regions and every computed number go into the database, so runs can be
compared later or exported for the research write-up.
"""
import pandas as pd
from sqlalchemy import text

from .db import get_engine
from .factors import peak_load_share


def save_scenario(site, it_mw, util, pue, wue, cooling_type, r, months=None, engine=None) -> int:
    engine = engine or get_engine()
    with engine.begin() as c:
        sid = c.execute(text("""
            INSERT INTO scenarios (lat, lon, it_mw, utilization, pue, wue, cooling_type,
                                   subregion_code, basin_id)
            VALUES (:lat, :lon, :mw, :u, :p, :w, :ct, :sub, :basin)"""),
            {"lat": site.lat, "lon": site.lon, "mw": it_mw, "u": util, "p": pue, "w": wue,
             "ct": cooling_type, "sub": site.subregion_code, "basin": site.basin_id}).lastrowid
        c.execute(text("""
            INSERT INTO results (scenario_id, it_mwh, total_mwh, cost_usd, co2e_tonnes, nox_tonnes,
                                 so2_tonnes, onsite_water_l, offsite_water_l, peak_load_share)
            VALUES (:id, :it, :tot, :cost, :co2, :nox, :so2, :on, :off, :pls)"""),
            {"id": sid, "it": r.it_mwh, "tot": r.total_mwh, "cost": r.cost_usd, "co2": r.co2e_tonnes,
             "nox": r.nox_tonnes, "so2": r.so2_tonnes, "on": r.onsite_water_l, "off": r.offsite_water_l,
             "pls": peak_load_share(it_mw, pue, site.ba_p99_mw)})
        for m in months or []:
            c.execute(text("""INSERT INTO monthly_results (scenario_id, month, wue, pue, water_l, mwh)
                              VALUES (:id, :m, :w, :p, :wl, :mwh)"""),
                      {"id": sid, "m": m.month, "w": m.wue, "p": m.pue,
                       "wl": m.onsite_water_l + (m.offsite_water_l or 0), "mwh": m.total_mwh})
    return sid


def list_scenarios(engine=None) -> pd.DataFrame:
    engine = engine or get_engine()
    with engine.connect() as c:
        return pd.read_sql(text("""
            SELECT s.scenario_id, s.created_at, s.lat, s.lon, s.it_mw, s.utilization, s.pue, s.wue,
                   s.cooling_type, s.subregion_code, r.total_mwh, r.co2e_tonnes,
                   r.onsite_water_l, r.offsite_water_l, r.cost_usd, r.peak_load_share
            FROM scenarios s JOIN results r USING (scenario_id) ORDER BY s.scenario_id DESC"""), c)
