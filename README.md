# AI Data Center Impact Simulator

Drop a pin anywhere in the contiguous U.S., enter a data center size in MW, and see
all seven factors: electricity, carbon, water, seasonal cooling, renewables,
community profile and alternative sites, plus a siting optimizer.

Status (2026-12-20): Phases 1, 2 and the Phase 3 core are built and tested
(see "What's built" below). Everything was tested against a MariaDB stand-in for MySQL.

## What's built

| Phase | Piece | Where |
|---|---|---|
| 1a | Data load into MySQL | `scripts/run_phase1a.py` |
| 1b | Factors 1-3 + four-city test | `simulator/factors.py`, `scripts/test_cities.py` |
| 1c | Streamlit pin-drop map | `app.py` |
| fix | Water factor of the grid operator under the pin | `scripts/load_ba_boundaries.py` |
| 2a | Seasonal cooling, 12 months | `simulator/seasonal.py` |
| 2b | Renewables: grid share + solar needed | `simulator/renewables.py` |
| 2c | Community profile | `simulator/community.py` |
| 2d | Alternative sites ranking | `simulator/alternatives.py`, `scripts/load_candidate_sites.py` |
| 3a | Share of grid-operator peak demand | `scripts/load_ejscreen.py` | Archived EJScreen 2.3 tract percentiles (frozen data). |
| `simulator/scenarios.py` | Save a run to MySQL and list saved runs. |
| `scripts/load_ba_load.py` |
| 3b | Linear-program siting optimizer | `simulator/optimizer.py` (tab 7 of the app) |
| 3c | Workload-shifting comparison, 4 cities | `research/workload_shifting.py` → `research/workload_shifting_results.md` |

Also built: archived EJScreen 2.3 environmental-burden percentiles (factor 6),
wind power class at 50 m (factor 5), and a "Save scenario" button that writes
`scenarios`, `results` and `monthly_results` and exports them as CSV.

Not built yet: Wind Toolkit turbine output (needs an e-mail-registered NLR key),
cooling-type presets (Berkeley Lab's per-cooling-system PUE/WUE values are only in
report figures, and both copies of the report block automated download; read
Figures 4.4-4.5 of LBNL-2001637 by hand to add them).

## Use it online

The app runs on [Streamlit Community Cloud](https://share.streamlit.io) with its
data in a free [TiDB Cloud Starter](https://tidbcloud.com/free-trial) database
(MySQL-compatible; free tier: 5 GiB storage, 50 million request units a month).
This project's data uses about 50 MB of that.

How it fits together, in plain terms:
- The code lives in this GitHub repo. Streamlit Cloud runs `app.py` from it.
- The database address goes in the app's **Secrets** box on Streamlit Cloud as
  `SIM_DB_URL` (see `.streamlit/secrets.toml.example`). It is never in the code.
- The finished data tables ship with the code, compressed, in `data/seed/` (2.5 MB).
  The first time the app starts against an empty database it loads them
  (`simulator/seed.py`), so no 570 MB download is needed online.
- Cloud connections are encrypted (TLS) automatically; a local MySQL is not.

To redeploy from scratch: create a TiDB Cloud Starter instance, click **Connect**,
**Generate Password**, then put
`SIM_DB_URL = "mysql+pymysql://USER:PASSWORD@HOST:4000/dc_simulator"` in the app's
Secrets and deploy `app.py`. Optional: `NLR_API_KEY` (free at developer.nlr.gov)
so the solar tab does not hit the shared DEMO_KEY limit.

### Source code license note
The grid-operator outlines (`data/boundaries/ba_zones_us.gpkg`) come from
Electricity Maps under AGPL-3.0, which is why this repo is public: anyone using
the online app can get its full source here.

## Set up on your computer

```bash
pip install -r requirements.txt
# tell the scripts how to reach your local MySQL (keep the password out of the code)
export SIM_DB_URL="mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/dc_simulator"
#   Windows PowerShell:  $env:SIM_DB_URL="mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/dc_simulator"
python scripts/load_seed.py       # quick: fills the database from data/seed/ (~15 s, no downloads)
# or rebuild everything from the original sources:
python scripts/run_phase1a.py     # creates the database, downloads ~570 MB, loads all tables (~1 min after download)
python scripts/export_seed.py     # then refresh data/seed/ from the rebuilt tables
python scripts/test_cities.py     # Phase 1b checkpoint
streamlit run app.py              # the app
python research/workload_shifting.py   # Phase 3c study
# optional: export NLR_API_KEY=...  (free at developer.nlr.gov; otherwise the rate-limited DEMO_KEY is used)
```

The map outlines in `data/boundaries/` are already included. `run_phase1a.py` will
rebuild them anyway from the raw downloads.

## What each file does

| File | Plain-terms job |
|---|---|
| `db/schema.sql` | The MySQL tables. Follows the brief; every change is marked `CHANGE:` with the reason. |
| `simulator/config.py` | Where data lives, the database address, and the download link + citation for each source. |
| `scripts/download_data.py` | Downloads each raw file once into `data/raw/` and records the date (WRI requires "accessed on"). |
| `scripts/load_egrid.py` | eGRID → `grid_subregions` (emission rates, renewables) and `subregion_ba_mix` (which balancing authorities make each region's power). Saves region outlines. |
| `scripts/load_aqueduct.py` | Aqueduct → `water_basins` (annual + 12 monthly water stress scores). Saves basin and state outlines. |
| `scripts/load_water_factors.py` | Berkeley Lab Water IMPACT hourly data → annual and monthly liters of water per kWh, per balancing authority and per eGRID region. |
| `scripts/load_prices.py` | EIA-861 → `electricity_prices` (average industrial ¢/kWh by state). |
| `scripts/check_tables.py` | Phase 1a checkpoint: row counts and a summary table. |
| `simulator/lookup.py` | Given a lat/lon, finds the grid region, river basin and state, and pulls their numbers. |
| `simulator/factors.py` | The factor 1-3 formulas and defaults, each with its source. |
| `scripts/test_cities.py` | Phase 1b checkpoint: the brief's sanity check plus Seattle, Phoenix, Chicago, N. Virginia. |
| `scripts/load_ba_boundaries.py` | Grid-operator outlines so each pin gets its own operator's water factor. |
| `scripts/load_census.py` | ACS population + median income per census tract, with Gazetteer points. |
| `scripts/load_candidate_sites.py` | The 34 alternative sites, geocoded from the Census Gazetteer. |
| `scripts/load_ejscreen.py` | Archived EJScreen 2.3 tract percentiles (frozen data). |
| `simulator/scenarios.py` | Save a run to MySQL and list saved runs. |
| `scripts/load_ba_load.py` | Each grid operator's 2025 hourly demand peak (EIA-930). |
| `simulator/seasonal.py` | Monthly wet-bulb → monthly WUE pattern, monthly water and electricity. |
| `simulator/renewables.py` | PVWatts solar capacity factor at the pin, solar MW to match annual use. |
| `simulator/community.py` | People within 10/25 mi, approximate local income. |
| `simulator/alternatives.py` | Scores candidate sites with user weights, top 5 with trade-offs. |
| `simulator/optimizer.py` | Linear program: how many MW at each site under carbon, cost, water-stress, grid-strain and distance limits. |
| `research/workload_shifting.py` | Hourly carbon- vs water-aware load shifting across the four test cities. |
| `app.py` | Streamlit map: click to drop a pin, adjust settings in the sidebar, one tab per factor. |

## Formulas (from the brief)

- IT energy (MWh/yr) = MW × utilization × 8,760
- Total electricity (MWh/yr) = IT energy × PUE
- Cost ($/yr) = total MWh × 1,000 × state industrial price (¢/kWh) ÷ 100
- CO2e (metric t/yr) = total MWh × eGRID CO2e rate (lb/MWh) ÷ 2,204.6 (same for NOx, SO2)
- On-site water (L/yr) = IT energy (kWh) × WUE
- Power-plant water (L/yr) = total electricity (kWh) × regional water factor (L/kWh)

Sanity check from the brief (100 MW, 0.80, PUE 1.52, WUE 0.36, 800 lb/MWh):
1,065,216 MWh, 252.3 million L, 386,543 t CO2e. All three pass within 1%.

## Defaults and their sources

| Setting | Default | Source |
|---|---|---|
| Utilization | 0.75 (slider 0.50-0.90) | EPRI, *Powering Intelligence 2026* (Feb 2026): 75% average annual load factor for a large hyperscale facility. See `/assumptions-sources.md`. |
| PUE | 1.52 | Uptime Institute Global Data Center Survey 2026, industry-wide average |
| WUE | 0.36 L/kWh | LBNL 2024 U.S. Data Center Energy Usage Report, 2023 U.S. average |

## Data sources

| Data | Version | Where | License / citation |
|---|---|---|---|
| EPA eGRID | eGRID2023 Rev 2 (June 2025), still the latest in Dec 2026 | epa.gov/egrid | Public domain. U.S. EPA eGRID2023. |
| eGRID subregion shapes | eGRID2023 | epa.gov/egrid/egrid-mapping-files | Public domain |
| WRI Aqueduct 4.0 | Baseline annual + monthly (2023 release) | wri.org/data/aqueduct-global-maps-40-data | CC BY 4.0. "Source: WRI Aqueduct, accessed on 2026-12-20." Kuzma et al. 2023, doi:10.46830/writn.23.00061 |
| Berkeley Lab Water IMPACT | 2022 hourly, v1.1 (latest year posted) | HydroShare resource 2f54448714554f83b9655da108f0fd3f | CC BY 4.0. Siddik, Shehabi, Rao & Marston (2024), *Water Resources Research* 60(12), e2024WR038350 |
| EIA-861 prices | 2025 | eia.gov/electricity/data/state | Public domain |
| EIA-930 hourly demand | 2025 | eia.gov/electricity/gridmonitor (bulk six-month files) | Public domain |
| Grid-operator outlines | current | Electricity Maps `geo/world.geojson` (GitHub) | AGPL-3.0: publish the app's source if you publish the app |
| Census ACS 5-year | 2020-2024, tables B01003, B19013 | www2.census.gov table-based summary file | Public domain |
| Census Gazetteer | 2024 tracts, places, counties | www2.census.gov | Public domain |
| NASA POWER | monthly climatology 2001-2025 (T2M, RH2M, WS50M) | power.larc.nasa.gov API (live, cached) | Public, cite NASA POWER |
| EJScreen 2.3 (archived) | 2024 data, tract level | Harvard Dataverse doi:10.7910/DVN/RLR5AX | CC0; frozen, no longer updated by EPA |
| NLR PVWatts v8 | NSRDB typical year | developer.nlr.gov API (live, cached) | Free key |

### Method sources for Phase 2-3
- Wet-bulb: Stull (2011), *J. Appl. Meteor. Climatol.* 50(11):2267-2269. Check: 20 °C, 50% RH → 13.7 °C (matches the paper).
- Cooling-tower WUE curve (shape only): Sen Gupta, Hossen, Li, Ren, Islam (2024), ACM e-Energy, Eq. 2. Check: 40/50/60/70/80 °F → 1.38/1.52/1.62/1.68/1.71 L/kWh.
- Candidate sites: CBRE *North America Data Center Trends H1 2026*; Google campus list. See `/assumptions-sources.md`.
- Ranking (weighted sum of min-max scaled metrics) and the optimizer's 5% per-grid cap are design choices, labeled as such in the app.

### Can the Berkeley Lab water factors be downloaded?
Yes, but not from the tool's web page: waterimpacttool.lbl.gov sits behind a browser
check that scripts can't pass. The same data (hourly factors per balancing authority,
2018-2022, plus the method notebook) is posted on HydroShare under CC BY 4.0, and the
download script pulls it from there through HydroShare's public API.

## Assumptions and limits to flag

1. **Water factor geography.** Water IMPACT factors are per grid operator (balancing authority). The pin gets the factor of the operator it sits in (Electricity Maps outlines). Where an operator has no factor (mostly points on lakes or the coast) it falls back to the eGRID-region average, weighted by eGRID2023 plant generation. The fix moved N. Virginia from 10.09 L/kWh (SRVC region average, which includes Duke's reservoirs) to 1.96 L/kWh (PJM).
2. **Hydro reservoir evaporation.** The headline power-plant water figure counts evaporation from reservoirs whose main purpose is hydropower (Berkeley Lab's method). Without it, numbers drop 3-15×. The app shows both.
3. **Year mismatch.** eGRID is 2023, water factors 2022, prices 2025, EIA-930 demand 2025.
4. **Electricity price** is the state average for industrial customers; real data center contracts are negotiated.
5. **Peak-load share** divides the facility's full-load draw (MW × PUE) by the grid operator's 99th-percentile hour, because single top hours in EIA-930 can be bad data (AZPS's top hour is 10,529 MW vs 7,704 MW at the 99th percentile).
6. **Carbon vs water geography.** Carbon uses the eGRID region (as the brief says); water uses the grid operator. In Seattle the region average (NWPP, 635 lb/MWh) is far dirtier than Seattle City Light itself.
7. **Seasonal model.** The cooling-tower curve gives only the monthly shape; the annual total stays at your WUE. The curve is flat above ~70 °F wet-bulb, so seasonal swings are modest (about ±15%). PUE is held constant.
8. **Income near the pin** is a population-weighted average of tract medians, not a true median.
9. **Layer B candidate sites** use the most populous place in each eGRID region rather than the PNNL data center atlas the research note suggested (no extra source needed). Secaucus, NJ stands in for the NY Tri-State market (my choice).
10. **Workload shifting**: Chicago and N. Virginia share PJM data at grid-operator level; on-site cooling water held constant; no latency or deadline limits.
11. **Not built**: cooling-type presets, Wind Toolkit turbine output. Wind is shown as mean 50 m speed and NREL wind power class (Elliott et al. 1986) from NASA POWER's ~50 km grid.
12. Alaska, Hawaii and Puerto Rico have no water factor; the app covers the contiguous U.S. as the brief specifies. State outlines are built from Aqueduct's GADM state tags rather than Census files.
