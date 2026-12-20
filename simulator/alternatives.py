"""Factor 7 (version 1): rank fixed candidate sites against the user's pin.

Plain terms: run the same facility (same MW, utilization, PUE, WUE) at every
candidate site, score each on four metrics where lower is better, and list the
best 5 with the trade-offs versus the pin ("-40% water, +15% carbon").

Score = weighted sum of min-max normalized metrics (0 = best candidate,
1 = worst), with user-set weights. Metrics:
  carbon       t CO2e/yr                (factor 2)
  water        on-site + power-plant L/yr (factor 3)
  water stress Aqueduct baseline score 0-5 at the site
  cost         $/yr at state industrial price (factor 1)
Min-max scaling and a weighted sum are the simplest transparent multi-criteria
method; this is a design choice, not taken from a paper.
"""
import pandas as pd
from sqlalchemy import text

from .db import get_engine
from .factors import compute
from .lookup import lookup

METRICS = {"carbon": "co2e_tonnes", "water": "total_water_l", "water_stress": "bws_score",
           "cost": "cost_usd"}


def candidate_table(engine=None) -> pd.DataFrame:
    engine = engine or get_engine()
    with engine.connect() as c:
        return pd.read_sql(text("SELECT site_id, name, layer, lat, lon FROM candidate_sites"), c)


def evaluate(sites, it_mw, util, pue, wue) -> pd.DataFrame:
    """sites: list of (name, SiteData). Returns one row of metrics per site."""
    rows = []
    for name, s in sites:
        r = compute(it_mw, s, util, pue, wue)
        rows.append({"name": name, "lat": s.lat, "lon": s.lon, "grid": s.subregion_code, "ba": s.ba_code, "state": s.state,
                     "co2e_tonnes": r.co2e_tonnes, "total_water_l": r.total_water_l,
                     "bws_score": s.bws_score, "bws_label": s.bws_label, "cost_usd": r.cost_usd})
    return pd.DataFrame(rows)


def rank(pin_row: pd.Series, cands: pd.DataFrame, weights: dict, top: int = 5,
         pin_latlon=None, min_miles: float = 50) -> pd.DataFrame:
    """Candidates within min_miles of the pin are skipped (they are the same place)."""
    if pin_latlon is not None and "lat" in cands:
        from .community import _haversine_mi
        far = [_haversine_mi(*pin_latlon, a, o) > min_miles for a, o in zip(cands["lat"], cands["lon"])]
        cands = cands[far]
    allv = pd.concat([cands, pin_row.to_frame().T], ignore_index=True)
    score = pd.Series(0.0, index=cands.index)
    wsum = sum(weights.values()) or 1
    for k, col in METRICS.items():
        v = pd.to_numeric(allv[col], errors="coerce")
        lo, hi = v.min(), v.max()
        norm = (pd.to_numeric(cands[col], errors="coerce") - lo) / (hi - lo) if hi > lo else 0
        score += weights.get(k, 0) * norm.fillna(1)       # missing data counts as worst
    out = cands.assign(score=score / wsum).sort_values("score").head(top).copy()
    # % change only for quantities; water stress is a 0-5 score, so show its label instead
    for k in ("carbon", "water", "cost"):
        col = METRICS[k]
        base = pd.to_numeric(pin_row[col], errors="coerce")
        out[f"{k}_vs_pin_pct"] = ((pd.to_numeric(out[col]) - base) / base * 100) if base else None
    return out
