# AI Data Center Impact Simulator

**[Live demo →](https://ai-datacenter-impact-simulator-eivkzuf89njwirwb4h7673.streamlit.app/)**

Drop a pin anywhere in the contiguous U.S., enter a data center size in MW, and see
what it would cost the local grid, climate and water supply — then compare it with
lower-impact sites.

Built with Python, Streamlit, MySQL and public federal and research datasets
(EPA eGRID, WRI Aqueduct, Berkeley Lab, EIA, Census, NASA POWER, NLR).

## What it shows

1. **Electricity** — annual use, cost at the state industrial rate, and share of the local grid operator's peak demand
2. **Carbon** — CO2e, NOx and SO2 from the regional grid mix
3. **Water** — on-site cooling water plus the water power plants use to generate the electricity
4. **Seasonal cooling** — month-by-month water and power, driven by local wet-bulb temperature
5. **Renewables** — the grid's renewable share and the solar capacity needed to match annual use
6. **Community** — population and income within 10 and 25 miles, plus environmental-burden percentiles
7. **Alternative sites** — 34 candidate locations ranked by user-weighted criteria

A linear-program **siting optimizer** splits a target capacity across sites under carbon,
cost, water-stress and grid-strain limits. A separate study in `research/` estimates how
much carbon and water could be saved by shifting flexible AI workloads between regions
hour by hour ([results](research/workload_shifting_results.md)).

## Run it locally

```bash
pip install -r requirements.txt
export SIM_DB_URL="mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/dc_simulator"
python scripts/load_seed.py      # fill the database from data/seed/ (~15 s, no downloads)
streamlit run app.py
```

To rebuild every table from the original sources instead (~570 MB download):
`python scripts/build_database.py`, then `python scripts/export_seed.py` to refresh the seed files.

Optional: set `NLR_API_KEY` (free at developer.nlr.gov) so the solar tab doesn't share the rate-limited demo key.

## Project layout

| Path | Contents |
|---|---|
| `app.py` | Streamlit app: map, sidebar settings, one tab per factor |
| `simulator/` | Core logic: location lookup, factor calculations, seasonal model, ranking, optimizer |
| `scripts/` | Download and load each dataset into MySQL; `test_cities.py` validates the formulas |
| `db/schema.sql` | Database schema |
| `data/seed/` | Compressed copies of every reference table (2.5 MB) |
| `data/boundaries/` | Map outlines for grid regions, grid operators, water basins and states |
| `research/` | Workload-shifting study |

## Core formulas

- IT energy (MWh/yr) = MW × utilization × 8,760
- Total electricity (MWh/yr) = IT energy × PUE
- CO2e (t/yr) = total MWh × eGRID CO2e rate (lb/MWh) ÷ 2,204.6
- On-site water (L/yr) = IT energy (kWh) × WUE
- Power-plant water (L/yr) = total electricity (kWh) × grid operator's water factor (L/kWh)

Defaults: utilization 0.75 (EPRI 2026), PUE 1.52 (Uptime Institute 2026), WUE 0.36 L/kWh
(LBNL 2024). All are adjustable in the app. `scripts/test_cities.py` checks the formulas
against a hand calculation (within 1%) and runs Seattle, Phoenix, Chicago and Northern Virginia.

## Data sources

| Data | Version | License |
|---|---|---|
| EPA eGRID | 2023 Rev 2 | Public domain |
| WRI Aqueduct 4.0 water stress | 2023 | CC BY 4.0 (Kuzma et al. 2023) |
| Berkeley Lab Water IMPACT factors | 2022 hourly, v1.1 (via HydroShare) | CC BY 4.0 (Siddik et al. 2024) |
| EIA-861 electricity prices | 2025 | Public domain |
| EIA-930 hourly demand | 2025 | Public domain |
| Census ACS 5-year + Gazetteer | 2020–2024 | Public domain |
| EJScreen 2.3 (archived) | 2024, Harvard Dataverse | CC0 |
| NASA POWER climate | 2001–2025 monthly | Public |
| NLR PVWatts v8 | NSRDB typical year | Free API key |
| Grid-operator outlines | Electricity Maps | AGPL-3.0 |

Methods: wet-bulb temperature from Stull (2011); monthly cooling-water shape from
Sen Gupta et al. (2024); candidate markets from CBRE *North America Data Center Trends H1 2026*.

## Assumptions and limitations

- **Mixed data years.** eGRID is 2023, water factors 2022, prices and demand 2025.
- **Water uses the grid operator, carbon uses the eGRID region.** In Seattle, the regional
  carbon average is much dirtier than Seattle City Light's own mix.
- **Hydropower evaporation** is included in the headline power-plant water figure (Berkeley
  Lab's method); the app also shows the number without it, which is 3–15× lower.
- **Prices** are state industrial averages; real data center contracts are negotiated.
- **Seasonal model** borrows only the shape of a cooling-tower curve and holds PUE constant,
  so monthly swings are modest (about ±15%).
- **Coverage** is the contiguous U.S.; Alaska, Hawaii and Puerto Rico have no water factors.

## Deployment

The live app runs on Streamlit Community Cloud with a TiDB Cloud (MySQL-compatible)
database. The connection string goes in the app's Secrets as `SIM_DB_URL`
(see `.streamlit/secrets.toml.example`); on first start against an empty database the
app loads `data/seed/` automatically.

## Roadmap

- Cooling-type presets with their own PUE/WUE values
- Turbine-level wind output from the NLR Wind Toolkit

## License note

The grid-operator outlines come from Electricity Maps under AGPL-3.0, so this
repository's source is public for anyone using the hosted app.
