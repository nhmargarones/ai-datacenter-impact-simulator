"""Factor 7 (version 2): linear-programming siting optimizer.

Plain terms: instead of ranking sites one at a time, decide HOW MANY MW to put
at each candidate site so the total reaches the target, while keeping the
weighted mix of carbon, water and cost as low as possible and respecting
limits the user sets.

Decision variables: x_i = IT MW placed at candidate site i (x_i >= 0).
Objective (minimize):  sum_i x_i * (w_c*carbon_i/C + w_w*water_i/W + w_$*cost_i/K)
   where carbon_i, water_i, cost_i are per-MW annual impacts at site i (from
   factors 1-3), and C, W, K are the averages across eligible sites, so the
   weights are unit-free.
Constraints:
   sum_i x_i = target MW                                     (build it all)
   x_i * PUE <= cap_share * grid operator near-peak demand  (no single grid strained)
   sum_i x_i * carbon_i <= max carbon   (optional)
   sum_i x_i * cost_i   <= max cost     (optional)
   x_i = 0 where water stress score > max_stress, or distance from the user
   region > max_miles (latency proxy)                         (site filters)
Solver: SciPy linprog with the HiGHS method. Because everything is linear,
the answer is the true optimum for these inputs, and the solver also reports
which limits are binding (their "shadow prices").
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from .community import _haversine_mi


@dataclass
class OptResult:
    ok: bool
    message: str
    allocation: pd.DataFrame | None
    totals: dict | None


def optimize(per_mw: pd.DataFrame, target_mw: float, pue: float, weights: dict,
             cap_share: float = 0.05, max_stress: float | None = None,
             max_carbon_t: float | None = None, max_cost_usd: float | None = None,
             region: tuple | None = None, max_miles: float | None = None) -> OptResult:
    """per_mw: one row per site with co2e_tonnes, total_water_l, cost_usd, bws_score,
    ba_p99_mw, lat, lon, name, computed for a 1 MW facility."""
    d = per_mw.copy().reset_index(drop=True)
    ok = d[["co2e_tonnes", "total_water_l", "cost_usd"]].notna().all(axis=1)
    if max_stress is not None:
        ok &= d["bws_score"].fillna(5) <= max_stress
    if region is not None and max_miles:
        ok &= np.array([_haversine_mi(*region, a, o) <= max_miles for a, o in zip(d.lat, d.lon)])
    d = d[ok].reset_index(drop=True)
    if d.empty:
        return OptResult(False, "No candidate site passes the filters.", None, None)

    norm = {k: d[k].mean() or 1 for k in ("co2e_tonnes", "total_water_l", "cost_usd")}
    c = (weights.get("carbon", 1) * d["co2e_tonnes"] / norm["co2e_tonnes"]
         + weights.get("water", 1) * d["total_water_l"] / norm["total_water_l"]
         + weights.get("cost", 1) * d["cost_usd"] / norm["cost_usd"]).to_numpy()

    a_ub, b_ub = [], []
    if max_carbon_t is not None:
        a_ub.append(d["co2e_tonnes"].to_numpy()); b_ub.append(max_carbon_t)
    if max_cost_usd is not None:
        a_ub.append(d["cost_usd"].to_numpy()); b_ub.append(max_cost_usd)
    caps = (cap_share * d["ba_p99_mw"].fillna(0) / pue).to_numpy()   # IT MW limit per site
    res = linprog(c, A_ub=np.array(a_ub) if a_ub else None, b_ub=b_ub or None,
                  A_eq=np.ones((1, len(d))), b_eq=[target_mw],
                  bounds=list(zip([0] * len(d), caps)), method="highs")
    if not res.success:
        return OptResult(False, "No feasible plan: loosen a limit (per-grid cap, carbon, cost "
                                "or water stress) or lower the target. " + res.message, None, None)
    d["it_mw"] = res.x
    alloc = d[d["it_mw"] > 1e-6].sort_values("it_mw", ascending=False)
    tot = {"it_mw": float(res.x.sum()),
           "co2e_tonnes": float(res.x @ d["co2e_tonnes"]),
           "total_water_l": float(res.x @ d["total_water_l"]),
           "cost_usd": float(res.x @ d["cost_usd"]),
           "sites_used": int(len(alloc)),
           "at_grid_cap": int((np.isclose(res.x, caps) & (res.x > 0)).sum())}
    return OptResult(True, "Optimal", alloc, tot)
