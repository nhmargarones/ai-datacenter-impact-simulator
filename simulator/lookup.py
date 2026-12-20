"""Pin lookup: which eGRID subregion, water basin and state is a point in?

Plain terms: we load three map layers once (grid regions, river basins,
states) and, for a latitude/longitude, find the polygon that contains it.
Then we fetch that region's numbers from MySQL.
"""
from dataclasses import dataclass
from functools import lru_cache

import geopandas as gpd
from shapely.geometry import Point
from sqlalchemy import text

from .config import BOUNDARY_DIR
from .db import get_engine


@lru_cache(maxsize=None)
def _layer(name: str) -> gpd.GeoDataFrame:
    return gpd.read_file(BOUNDARY_DIR / name)


def _find(layer: str, lat: float, lon: float, col: str):
    gdf = _layer(layer)
    pt = Point(lon, lat)                       # shapely wants (x=lon, y=lat)
    hits = gdf.iloc[gdf.sindex.query(pt, predicate="intersects")]
    if len(hits):
        return hits.iloc[0][col]
    # pin just outside a simplified coastline: take the nearest polygon within ~5 km
    idx = gdf.sindex.nearest(pt, max_distance=0.05, return_all=False)[1]
    return gdf.iloc[idx[0]][col] if len(idx) else None


@dataclass
class SiteData:
    lat: float
    lon: float
    subregion_code: str | None
    subregion_name: str | None
    ba_code: str | None
    water_factor_basis: str | None     # 'balancing_authority' or 'egrid_subregion'
    state: str | None
    basin_id: int | None
    co2e_lb_per_mwh: float | None
    nox_lb_per_mwh: float | None
    so2_lb_per_mwh: float | None
    renewable_pct: float | None
    ewif_l_per_kwh: float | None
    ewif_no_hydro_l_per_kwh: float | None
    price_cents_per_kwh: float | None
    price_year: int | None
    bws_score: float | None
    bws_label: str | None
    bws_monthly: list | None
    ba_p99_mw: float | None = None      # grid operator's 99th-percentile hourly demand (EIA-930, 2025)
    ba_peak_mw: float | None = None


def lookup(lat: float, lon: float, engine=None) -> SiteData:
    engine = engine or get_engine()
    sub = _find("egrid2023_subregions.gpkg", lat, lon, "subregion_code")
    basin = _find("aqueduct_basins_us.gpkg", lat, lon, "basin_id")
    state = _find("us_states.gpkg", lat, lon, "state")
    ba = _find("ba_zones_us.gpkg", lat, lon, "ba_code")
    with engine.connect() as c:
        g = c.execute(text("""
            SELECT g.name, g.co2e_lb_per_mwh, g.nox_lb_per_mwh, g.so2_lb_per_mwh,
                   g.renewable_pct, w.ewif_l_per_kwh, w.ewif_no_hydro_l_per_kwh
            FROM grid_subregions g LEFT JOIN water_factors w
              ON w.region_type='egrid_subregion' AND w.region_code=g.subregion_code
            WHERE g.subregion_code=:s"""), {"s": sub}).mappings().first() or {}
        p = c.execute(text("SELECT industrial_cents_per_kwh, year FROM electricity_prices WHERE state=:s"),
                      {"s": state}).mappings().first() or {}
        # Prefer the water factor of the grid operator (BA) under the pin;
        # fall back to the eGRID-region average if that BA has no factor.
        wba = c.execute(text("""SELECT ewif_l_per_kwh, ewif_no_hydro_l_per_kwh FROM water_factors
                                WHERE region_type='balancing_authority' AND region_code=:b"""),
                        {"b": ba}).mappings().first()
        ld = c.execute(text("SELECT peak_mw, p99_mw FROM ba_load WHERE ba_code=:b"),
                       {"b": ba}).mappings().first() or {}
        b = c.execute(text("SELECT * FROM water_basins WHERE basin_id=:b"),
                      {"b": None if basin is None else int(basin)}).mappings().first() or {}
    f = lambda v: None if v is None else float(v)
    water = wba if wba and wba["ewif_l_per_kwh"] is not None else g
    basis = ("balancing_authority" if water is wba else
             "egrid_subregion" if g.get("ewif_l_per_kwh") is not None else None)
    return SiteData(
        lat=lat, lon=lon, subregion_code=sub, subregion_name=g.get("name"), state=state,
        ba_code=ba, water_factor_basis=basis,
        basin_id=None if basin is None else int(basin),
        co2e_lb_per_mwh=f(g.get("co2e_lb_per_mwh")), nox_lb_per_mwh=f(g.get("nox_lb_per_mwh")),
        so2_lb_per_mwh=f(g.get("so2_lb_per_mwh")), renewable_pct=f(g.get("renewable_pct")),
        ewif_l_per_kwh=f(water.get("ewif_l_per_kwh")),
        ewif_no_hydro_l_per_kwh=f(water.get("ewif_no_hydro_l_per_kwh")),
        price_cents_per_kwh=f(p.get("industrial_cents_per_kwh")), price_year=p.get("year"),
        bws_score=f(b.get("bws_score")), bws_label=b.get("bws_label"),
        bws_monthly=[f(b.get(f"bws_m{m:02d}")) for m in range(1, 13)] if b else None,
        ba_p99_mw=f(ld.get("p99_mw")), ba_peak_mw=f(ld.get("peak_mw")),
    )
