"""Phase 2d data: the fixed list of alternative sites (factor 7, version 1).

Two layers (see /assumptions-sources.md section 3):
  A. Today's data center markets (CBRE North America Data Center Trends
     H1 2026 primary/emerging markets; Google campus list, datacenters.google/efficiency).
  B. One representative point for every contiguous-U.S. eGRID region that has
     no Layer A site, so every grid is represented.

Every coordinate comes from the Census 2024 Gazetteer (the internal point of
the named place or county), not typed by hand.

Layer B rule (CHANGE from the research note, which suggested the PNNL data
center atlas): the most populous Census place in that eGRID region (ACS
2020-2024 B01003). Reproducible and needs no extra data source.

Run:  python scripts/load_candidate_sites.py   (after load_egrid / load_aqueduct)
"""
import sys
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
from simulator.config import RAW_DIR, SOURCES
from simulator.db import get_engine, replace_rows
from simulator.lookup import _find

CBRE = "CBRE North America Data Center Trends H1 2026"
GOOG = "Google data center campus list (datacenters.google/efficiency)"
# (display name, Gazetteer kind, state, exact Gazetteer NAME, why)
LAYER_A = [
    ("Northern Virginia (Loudoun Co.)", "county", "VA", "Loudoun County", f"Largest U.S. market; {CBRE}"),
    ("Atlanta, GA", "place", "GA", "Atlanta city", f"Primary market; {CBRE}"),
    ("Chicago, IL", "place", "IL", "Chicago city", f"Primary market; {CBRE}"),
    ("Dallas, TX", "place", "TX", "Dallas city", f"Primary market (Dallas-Fort Worth); {CBRE}"),
    ("Hillsboro, OR", "place", "OR", "Hillsboro city", f"Primary market; {CBRE}"),
    ("Secaucus, NJ (NY Tri-State)", "place", "NJ", "Secaucus town", f"Primary market (NY Tri-State; Secaucus chosen as its main hub); {CBRE}"),
    ("Phoenix, AZ", "place", "AZ", "Phoenix city", f"Primary market; {CBRE}"),
    ("Santa Clara, CA (Silicon Valley)", "place", "CA", "Santa Clara city", f"Primary market; {CBRE}"),
    ("Ector County, TX (West Texas)", "county", "TX", "Ector County", f"Emerging AI campus area; {CBRE}"),
    ("New Carlisle, IN", "place", "IN", "New Carlisle town", f"Emerging area; {CBRE}"),
    ("Council Bluffs, IA", "place", "IA", "Council Bluffs city", f"Google campus; {GOOG}"),
    ("The Dalles, OR", "place", "OR", "The Dalles city", f"Google campus; {GOOG}"),
    ("New Albany, OH (Central Ohio)", "place", "OH", "New Albany city", f"Google campus; {GOOG}"),
    ("Papillion, NE (Omaha area)", "place", "NE", "Papillion city", f"Google campus; {GOOG}"),
    ("Mayes County, OK", "county", "OK", "Mayes County", f"Google campus; {GOOG}"),
    ("Storey County, NV (Reno area)", "county", "NV", "Storey County", f"Google campus; {GOOG}"),
    ("Henderson, NV", "place", "NV", "Henderson city", f"Google campus; {GOOG}"),
    ("Berkeley County, SC", "county", "SC", "Berkeley County", f"Google campus; {GOOG}"),
    ("Lenoir, NC", "place", "NC", "Lenoir city", f"Google campus; {GOOG}"),
    ("Jackson County, AL", "county", "AL", "Jackson County", f"Google campus; {GOOG}"),
    ("Clarksville, TN", "place", "TN", "Clarksville city", f"Google campus; {GOOG}"),
    ("Midlothian, TX", "place", "TX", "Midlothian city", f"Google campus; {GOOG}"),
    ("Fort Wayne, IN", "place", "IN", "Fort Wayne city", f"Google campus; {GOOG}"),
]
LOWER48 = ["AZNM", "CAMX", "ERCT", "FRCC", "MROE", "MROW", "NEWE", "NWPP", "NYCW", "NYLI", "NYUP",
           "RFCE", "RFCM", "RFCW", "RMPA", "SPNO", "SPSO", "SRMV", "SRMW", "SRSO", "SRTV", "SRVC"]


def gaz(key: str) -> pd.DataFrame:
    with zipfile.ZipFile(RAW_DIR / SOURCES[key]["file"]) as z, z.open(z.namelist()[0]) as f:
        g = pd.read_csv(f, sep="\t", dtype={"GEOID": str}, encoding="latin-1")
    g.columns = [c.strip() for c in g.columns]
    return g


def main() -> None:
    places, counties = gaz("gaz_places"), gaz("gaz_counties")
    rows = []
    for name, kind, st, gname, why in LAYER_A:
        g = places if kind == "place" else counties
        hit = g[(g["USPS"] == st) & (g["NAME"] == gname)]
        if len(hit) != 1:
            raise ValueError(f"Gazetteer match for {gname}, {st}: {len(hit)} rows")
        h = hit.iloc[0]
        rows.append({"name": name, "layer": "A", "why": why, "lat": h["INTPTLAT"], "lon": h["INTPTLONG"],
                     "geocode_source": f"Census 2024 Gazetteer {kind} {h['GEOID']}"})

    for r in rows:
        r["subregion_code"] = _find("egrid2023_subregions.gpkg", r["lat"], r["lon"], "subregion_code")

    # ---- Layer B: most populous place in each uncovered eGRID region ----
    pop = pd.read_csv(RAW_DIR / SOURCES["acs_pop"]["file"], sep="|", dtype=str)
    pop = pop[pop["GEO_ID"].str.startswith("1600000US")]
    pop = pd.Series(pd.to_numeric(pop["B01003_E001"]).values, index=pop["GEO_ID"].str[9:])
    places["population"] = places["GEOID"].map(pop)
    covered = {r["subregion_code"] for r in rows}
    big = places.sort_values("population", ascending=False).head(3000)   # candidates
    for sub in LOWER48:
        if sub in covered:
            continue
        for _, p in big.iterrows():
            if _find("egrid2023_subregions.gpkg", p["INTPTLAT"], p["INTPTLONG"], "subregion_code") == sub:
                rows.append({"name": f"{p['NAME'].rsplit(' ', 1)[0]}, {p['USPS']}", "layer": "B",
                             "why": f"Most populous place in eGRID {sub} (ACS 2020-2024, pop {int(p['population']):,})",
                             "lat": p["INTPTLAT"], "lon": p["INTPTLONG"], "subregion_code": sub,
                             "geocode_source": f"Census 2024 Gazetteer place {p['GEOID']}"})
                break
    df = pd.DataFrame(rows)
    df["basin_id"] = [_find("aqueduct_basins_us.gpkg", a, o, "basin_id") for a, o in zip(df.lat, df.lon)]
    df["basin_id"] = df["basin_id"].astype("Int64").astype(object).where(df["basin_id"].notna(), None)
    n = replace_rows(get_engine(), "candidate_sites", df)
    print(f"candidate_sites: {n} ({(df.layer == 'A').sum()} markets + {(df.layer == 'B').sum()} grid-region sites)")
    print(df[["name", "layer", "subregion_code"]].to_string(index=False))


if __name__ == "__main__":
    main()
