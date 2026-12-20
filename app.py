"""AI Data Center Impact Simulator: Streamlit pin-drop app (factors 1-7).

Run:  streamlit run app.py

Plain terms: the sidebar holds the facility settings. Click the map to drop a
pin; the app looks up the grid region, grid operator, river basin and state
under it and shows each factor on its own tab.
"""
import json

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from simulator.alternatives import candidate_table, evaluate, rank
from simulator.community import EJ_FIELDS, profile
from simulator.config import RAW_DIR
from simulator.factors import DEFAULTS, DEFAULT_SOURCES, L_PER_GALLON, compute
from simulator.lookup import lookup
from simulator.optimizer import optimize
from simulator.scenarios import list_scenarios, save_scenario
from simulator.renewables import solar_capacity_factor, solar_mw_to_match, wind_class_50m
from simulator.seasonal import monthly_climate, seasonal
from simulator.seed import is_seeded, load_seed

st.set_page_config(page_title="AI Data Center Impact Simulator", layout="wide")


@st.cache_resource(show_spinner=False)
def ensure_data():
    """First start on a new (empty) database: load the reference tables from data/seed/."""
    try:
        ready = is_seeded()
    except Exception:          # database not created yet
        ready = False
    if not ready:
        with st.spinner("First start: loading the data into the database (about a minute)..."):
            load_seed()
    return True


ensure_data()
st.title("AI Data Center Impact Simulator")
st.caption("Click the map to drop a pin anywhere in the contiguous U.S.")

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
gal = lambda l: f"{l / L_PER_GALLON / 1e6:,.0f}M gal"

with st.sidebar:
    st.header("Facility")
    it_mw = st.number_input("IT capacity (MW)", 1.0, 5000.0, 100.0, step=10.0)
    util = st.slider("Utilization (annual IT load ÷ IT capacity)", 0.50, 0.90,
                     DEFAULTS["utilization"], 0.01, help=DEFAULT_SOURCES["utilization"])
    pue = st.slider("PUE (total facility power ÷ IT power)", 1.05, 2.00,
                    DEFAULTS["pue"], 0.01, help=DEFAULT_SOURCES["pue"])
    wue = st.slider("On-site WUE (L per kWh of IT energy)", 0.00, 2.00,
                    DEFAULTS["wue"], 0.01, help=DEFAULT_SOURCES["wue"])
    cooling_type = "custom"
    st.caption("Defaults: utilization 0.75 (EPRI 2026), PUE 1.52 (Uptime Institute 2026), "
               "WUE 0.36 L/kWh (Berkeley Lab 2024).")


@st.cache_data(show_spinner=False)
def cached_lookup(lat, lon):
    return lookup(lat, lon)


@st.cache_data(show_spinner=False)
def candidate_sites():
    ct = candidate_table()
    return [(r.name, lookup(float(r.lat), float(r.lon))) for r in ct.itertuples()]


if "pin" not in st.session_state:
    st.session_state.pin = (39.0438, -77.4874)   # Ashburn, VA

left, right = st.columns([3, 2])
with left:
    lat, lon = st.session_state.pin
    m = folium.Map(location=[39.5, -98.35], zoom_start=4)
    folium.Marker([lat, lon], tooltip=f"{lat:.4f}, {lon:.4f}").add_to(m)
    out = st_folium(m, height=520, use_container_width=True, returned_objects=["last_clicked"])
    if out and out.get("last_clicked"):
        new = (round(out["last_clicked"]["lat"], 4), round(out["last_clicked"]["lng"], 4))
        if new != st.session_state.pin:
            st.session_state.pin = new
            st.rerun()

site = cached_lookup(*st.session_state.pin)
if site.subregion_code is None or site.co2e_lb_per_mwh is None:
    right.warning("That point is outside the U.S. grid regions. Pick a point in the contiguous U.S.")
    st.stop()
r = compute(it_mw, site, util, pue, wue)

with right:
    st.subheader(f"Pin: {site.lat:.4f}, {site.lon:.4f}")
    st.write(f"**Grid region:** {site.subregion_name} ({site.subregion_code})  \n"
             f"**Grid operator:** {site.ba_code or 'n/a'} · **State:** {site.state}  \n"
             f"**Water stress:** {site.bws_label or 'no data'}")
    c1, c2 = st.columns(2)
    c1.metric("Electricity", f"{r.total_mwh/1e3:,.0f} GWh/yr")
    c2.metric("Carbon", f"{r.co2e_tonnes:,.0f} t CO2e/yr")
    c1.metric("On-site water", gal(r.onsite_water_l) + "/yr")
    c2.metric("Power-plant water", gal(r.offsite_water_l) + "/yr" if r.offsite_water_l else "n/a")

tabs = st.tabs(["1 Electricity", "2 Carbon", "3 Water", "4 Seasonal cooling",
                "5 Renewables", "6 Community", "7 Alternatives"])

with tabs[0]:
    c1, c2, c3 = st.columns(3)
    c1.metric("IT energy", f"{r.it_mwh/1e3:,.0f} GWh/yr")
    c2.metric("Total facility", f"{r.total_mwh/1e3:,.0f} GWh/yr")
    c3.metric("Cost", f"${r.cost_usd/1e6:,.1f}M/yr" if r.cost_usd else "n/a")
    st.caption(f"Cost uses {site.state}'s average industrial price, {site.price_cents_per_kwh} ¢/kWh "
               f"({site.price_year}, EIA-861). Real data center contracts are negotiated and can differ.")
    if site.ba_p99_mw:
        full = it_mw * pue
        share = full / site.ba_p99_mw * 100
        st.metric(f"Grid strain: share of {site.ba_code} near-peak demand", f"{share:.2f}%",
                  help="Facility draw at full IT load (MW × PUE) divided by the grid operator's "
                       "99th-percentile hourly demand in 2025 (EIA-930). The 99th percentile is used "
                       "instead of the single top hour, which can contain bad data.")
        st.caption(f"{full:,.0f} MW at full load vs {site.ba_p99_mw:,.0f} MW near-peak demand "
                   f"(top hour {site.ba_peak_mw:,.0f} MW). EIA Hourly Electric Grid Monitor, 2025.")

with tabs[1]:
    c1, c2, c3 = st.columns(3)
    c1.metric("CO2e", f"{r.co2e_tonnes:,.0f} t/yr")
    c2.metric("NOx", f"{r.nox_tonnes:,.0f} t/yr")
    c3.metric("SO2", f"{r.so2_tonnes:,.0f} t/yr")
    st.caption(f"eGRID2023 {site.subregion_code} output rates: {site.co2e_lb_per_mwh:,.0f} lb CO2e/MWh, "
               f"{site.nox_lb_per_mwh:.3f} lb NOx/MWh, {site.so2_lb_per_mwh:.3f} lb SO2/MWh.")

with tabs[2]:
    c1, c2 = st.columns(2)
    c1.metric("On-site (cooling)", gal(r.onsite_water_l) + "/yr")
    if r.offsite_water_l is not None:
        c2.metric("At power plants", gal(r.offsite_water_l) + "/yr")
        basis = (f"grid operator {site.ba_code}" if site.water_factor_basis == "balancing_authority"
                 else f"eGRID region {site.subregion_code}")
        st.caption(f"Power-plant water: {site.ewif_l_per_kwh:.2f} L/kWh for {basis} (Berkeley Lab Water "
                   f"IMPACT, 2022), including evaporation from hydropower reservoirs. Without reservoir "
                   f"evaporation: {gal(r.offsite_water_no_hydro_l)}/yr ({site.ewif_no_hydro_l_per_kwh:.2f} L/kWh). "
                   "How much reservoir evaporation to blame on electricity is debated, so both are shown.")

with tabs[3]:
    try:
        months = seasonal(site, it_mw, util, pue, wue)
        df = pd.DataFrame({
            "month": MONTHS,
            "On-site water (M gal)": [x.onsite_water_l / L_PER_GALLON / 1e6 for x in months],
            "Power-plant water (M gal)": [(x.offsite_water_l or 0) / L_PER_GALLON / 1e6 for x in months],
            "Electricity (GWh)": [x.total_mwh / 1e3 for x in months],
            "Wet-bulb (°C)": [x.wet_bulb_c for x in months],
            "On-site WUE (L/kWh)": [x.wue for x in months],
            "Water stress (0-5)": [x.bws_score for x in months],
        }).set_index("month")
        pk = max(months, key=lambda x: x.onsite_water_l)
        st.write(f"**Peak cooling-water month: {MONTHS[pk.month-1]}** "
                 f"(wet-bulb {pk.wet_bulb_c:.1f} °C, WUE {pk.wue:.2f} L/kWh). "
                 f"Water stress that month: {pk.bws_score if pk.bws_score is not None else 'n/a'} on a 0-5 scale.")
        st.bar_chart(df[["On-site water (M gal)"]], height=220)
        st.line_chart(df[["Water stress (0-5)"]], height=160)
        st.dataframe(df.round(2), width="stretch")
        st.caption("Monthly pattern: wet-bulb from NASA POWER monthly climate (2001-2025) via Stull (2011), "
                   "fed into the Sen Gupta et al. (2024) cooling-tower curve, then scaled so the year matches "
                   "your annual WUE. PUE is held constant (no published PUE-vs-temperature equation found). "
                   "Both are modeling assumptions.")
    except Exception as e:   # network or API failure
        st.info(f"Seasonal data unavailable right now ({e}).")

with tabs[4]:
    c1, c2, c3 = st.columns(3)
    c1.metric("Grid renewables", f"{site.renewable_pct:.1f}%", help="eGRID2023 resource mix, incl. hydro")
    try:
        pv = solar_capacity_factor(site.lat, site.lon)
        need = solar_mw_to_match(r.total_mwh, pv["capacity_factor_pct"])
        c2.metric("Solar capacity factor", f"{pv['capacity_factor_pct']:.1f}%")
        c3.metric("Solar to match annual use", f"{need:,.0f} MW-dc")
        st.caption(f"{pv['source']}, weather {pv['weather']}. Matches annual energy only, not every hour.")
    except Exception as e:
        st.info(f"Solar estimate unavailable right now ({e}).")
    try:
        ws = monthly_climate(site.lat, site.lon)["ws50m_annual"]
        wc, wl = wind_class_50m(ws)
        st.write(f"Mean wind speed at 50 m: **{ws:.1f} m/s**, wind power class **{wc} ({wl})** "
                 "(NASA POWER; classes from Elliott et al. 1986, NREL Wind Energy Resource Atlas). "
                 "NASA POWER is a ~50 km grid, so local ridges and coasts can differ.")
    except Exception:
        pass

with tabs[5]:
    p = profile(site.lat, site.lon)
    c1, c2, c3 = st.columns(3)
    c1.metric("People within 10 mi", f"{p['pop_10mi']:,}")
    c2.metric("People within 25 mi", f"{p['pop_25mi']:,}")
    c3.metric("Income within 10 mi (approx.)",
              f"${p['income_10mi_approx']:,.0f}" if p["income_10mi_approx"] else "n/a",
              help=f"Population-weighted average of tract median household incomes. "
                   f"U.S. median: ${p['us_median_hh_income']:,}")
    st.write(f"**Water stress the community already faces:** {site.bws_label or 'no data'}  \n"
             f"**Added air pollution from the facility's power:** {r.nox_tonnes:,.0f} t NOx and "
             f"{r.so2_tonnes:,.0f} t SO2 per year (spread across the region's power plants)")
    st.markdown("**Environmental burden already present** (national percentile, 0 = least burdened, "
                "100 = most; population-weighted across tracts within 10 mi)")
    ejp = p["ej_percentiles_10mi"]
    if any(v is not None for v in ejp.values()):
        st.dataframe(pd.DataFrame({"Indicator": [EJ_FIELDS[k] for k in ejp],
                                   "Percentile": [None if v is None else round(v) for v in ejp.values()]}),
                     hide_index=True, width="stretch")
    st.caption(f"{p['source']}. Environmental burden: EPA EJScreen 2.3 (2024 data), archived on Harvard "
               "Dataverse (doi:10.7910/DVN/RLR5AX, CC0) after EPA removed EJScreen in Feb 2025. "
               "These data are frozen and will not be updated by EPA.")

with tabs[6]:
    st.write("Weights (higher = matters more):")
    w1, w2, w3, w4 = st.columns(4)
    weights = {"carbon": w1.slider("Carbon", 0, 5, 1), "water": w2.slider("Water use", 0, 5, 1),
               "water_stress": w3.slider("Water stress", 0, 5, 1), "cost": w4.slider("Cost", 0, 5, 1)}
    cands = evaluate(candidate_sites(), it_mw, util, pue, wue)
    pin_row = evaluate([("Your pin", site)], it_mw, util, pue, wue).iloc[0]
    best = rank(pin_row, cands, weights, pin_latlon=(site.lat, site.lon))
    sign = lambda v: "n/a" if pd.isna(v) else f"{v:+.0f}%"
    st.dataframe(pd.DataFrame({
        "Site": best["name"], "Grid": best["grid"],
        "Carbon vs pin": best["carbon_vs_pin_pct"].map(sign),
        "Water vs pin": best["water_vs_pin_pct"].map(sign),
        "Cost vs pin": best["cost_vs_pin_pct"].map(sign),
        "Water stress": best["bws_label"], "Score (0 best)": best["score"].round(2),
    }), hide_index=True, width="stretch")
    st.caption(f"Your pin's water stress: {site.bws_label}. Candidates: 23 data center markets (CBRE H1 2026, "
               "Google campus list) plus the most populous city in each other lower-48 eGRID region. "
               "Score = weighted sum of min-max scaled metrics; sites within 50 miles of the pin are skipped.")

    st.markdown("---")
    st.markdown("#### Optimizer: split a build-out across sites (linear program)")
    o1, o2, o3 = st.columns(3)
    target = o1.number_input("Total IT MW to place", 10.0, 20000.0, 1000.0, step=100.0)
    cap = o2.slider("Max share of any grid's near-peak demand", 0.01, 0.20, 0.05, 0.01,
                    help="Limits grid strain: facility draw (MW × PUE) at a site ≤ this share of its "
                         "grid operator's 99th-percentile demand (EIA-930, 2025). Design choice, default 5%.")
    max_stress = o3.slider("Max water stress score (0-5)", 0.0, 5.0, 5.0, 0.5)
    o4, o5, o6 = st.columns(3)
    max_c = o4.number_input("Max carbon (kt CO2e/yr, 0 = no limit)", 0.0, 100000.0, 0.0, step=100.0)
    max_k = o5.number_input("Max cost ($M/yr, 0 = no limit)", 0.0, 100000.0, 0.0, step=100.0)
    max_mi = o6.number_input("Max miles from pin (latency, 0 = no limit)", 0.0, 3000.0, 0.0, step=100.0)
    per_mw = evaluate(candidate_sites(), 1.0, util, pue, wue).assign(
        ba_p99_mw=[s.ba_p99_mw for _, s in candidate_sites()])
    res = optimize(per_mw, target, pue, weights, cap_share=cap,
                   max_stress=max_stress if max_stress < 5 else None,
                   max_carbon_t=max_c * 1e3 or None, max_cost_usd=max_k * 1e6 or None,
                   region=(site.lat, site.lon), max_miles=max_mi or None)
    if not res.ok:
        st.warning(res.message)
    else:
        t = res.totals
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Sites used", t["sites_used"])
        a2.metric("Carbon", f"{t['co2e_tonnes']/1e3:,.0f} kt/yr")
        a3.metric("Water", gal(t["total_water_l"]) + "/yr")
        a4.metric("Cost", f"${t['cost_usd']/1e6:,.0f}M/yr")
        st.dataframe(pd.DataFrame({"Site": res.allocation["name"], "Grid operator": res.allocation["ba"],
                                   "IT MW": res.allocation["it_mw"].round(0),
                                   "Water stress": res.allocation["bws_label"]}),
                     hide_index=True, width="stretch")
        st.caption(f"{t['at_grid_cap']} site(s) hit the per-grid cap. Uses the same weights as the ranking "
                   "above (water-stress weight is applied as the filter instead). Solved with SciPy linprog (HiGHS).")

st.divider()
with st.expander("Saved scenarios"):
    if st.button("Save this scenario to MySQL"):
        try:
            months_ = seasonal(site, it_mw, util, pue, wue)
        except Exception:
            months_ = None
        sid = save_scenario(site, it_mw, util, pue, wue, cooling_type, r, months_)
        st.success(f"Saved as scenario {sid}.")
    saved = list_scenarios()
    if len(saved):
        st.dataframe(saved, hide_index=True, width="stretch")
        st.download_button("Download as CSV", saved.to_csv(index=False), "scenarios.csv")

log = json.loads((RAW_DIR / "download_log.json").read_text())
st.caption(
    "Sources: U.S. EPA eGRID2023 (Rev 2, 2025) · Source: WRI Aqueduct, accessed on "
    f"{log.get('aqueduct', {}).get('accessed', '?')} (CC BY 4.0) · Siddik, Shehabi, Rao & Marston (2024), "
    "Water IMPACT data, HydroShare (CC BY 4.0) · U.S. EIA Form 861 · U.S. Census Bureau ACS 2020-2024 · "
    "NASA POWER · NLR PVWatts · EPRI 2026 · Uptime Institute 2026 · LBNL 2024 · Sen Gupta et al. 2024 · "
    "Stull 2011 · Grid-operator outlines: Electricity Maps (AGPL-3.0)."
)
