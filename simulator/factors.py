"""Factors 1-3: electricity, carbon and water for one facility at one site.

Every formula comes from the project brief; every default names its source.
"""
from dataclasses import dataclass, asdict

HOURS_PER_YEAR = 8_760
LB_PER_METRIC_TON = 2_204.6       # brief: 1 metric ton = 2,204.6 lb
L_PER_GALLON = 3.78541            # 1 US gallon = 3.78541 L (NIST)

# ---- Defaults (user can change all of these in the app) ----
DEFAULTS = {
    # EPRI, "Powering Intelligence 2026" (Feb 2026): 75% average annual load
    # factor vs nameplate for a large hyperscale facility. Range 0.50-0.90.
    "utilization": 0.75,
    # Uptime Institute Global Data Center Survey 2026, industry-wide annual
    # average PUE. Large modern / AI facilities run lower (LBNL 2025: ~1.15).
    "pue": 1.52,
    # LBNL 2024 U.S. Data Center Energy Usage Report (LBNL-2001637): 2023
    # U.S. average on-site WUE 0.36 L/kWh of IT energy.
    "wue": 0.36,
}
DEFAULT_SOURCES = {
    "utilization": "EPRI, Powering Intelligence 2026 (Feb 2026), hyperscale annual load factor",
    "pue": "Uptime Institute Global Data Center Survey 2026, industry average",
    "wue": "LBNL 2024 U.S. Data Center Energy Usage Report, 2023 U.S. average",
}


@dataclass
class Results:
    it_mwh: float
    total_mwh: float
    cost_usd: float | None
    co2e_tonnes: float | None
    nox_tonnes: float | None
    so2_tonnes: float | None
    onsite_water_l: float
    offsite_water_l: float | None
    offsite_water_no_hydro_l: float | None

    @property
    def total_water_l(self):
        return self.onsite_water_l + (self.offsite_water_l or 0)

    def as_dict(self):
        d = asdict(self)
        d["total_water_l"] = self.total_water_l
        return d


def peak_load_share(it_mw: float, pue: float, ba_p99_mw: float | None) -> float | None:
    """Facility draw at full IT load (MW x PUE) / grid operator's 99th-pct hourly demand (EIA-930)."""
    return None if not ba_p99_mw else it_mw * pue / ba_p99_mw


def compute(it_mw: float, site, utilization: float = DEFAULTS["utilization"],
            pue: float = DEFAULTS["pue"], wue: float = DEFAULTS["wue"]) -> Results:
    """site is a lookup.SiteData (or anything with the same rate fields)."""
    # Factor 1 - electricity
    it_mwh = it_mw * utilization * HOURS_PER_YEAR          # IT energy
    total_mwh = it_mwh * pue                                # whole facility
    cost = (total_mwh * 1_000 * site.price_cents_per_kwh / 100
            if site.price_cents_per_kwh is not None else None)

    # Factor 2 - carbon and air pollutants (eGRID output rates, lb/MWh)
    t = lambda rate: None if rate is None else total_mwh * rate / LB_PER_METRIC_TON

    # Factor 3 - water
    onsite = it_mwh * 1_000 * wue                           # kWh x L/kWh
    off = lambda f: None if f is None else total_mwh * 1_000 * f

    return Results(
        it_mwh=it_mwh, total_mwh=total_mwh, cost_usd=cost,
        co2e_tonnes=t(site.co2e_lb_per_mwh), nox_tonnes=t(site.nox_lb_per_mwh),
        so2_tonnes=t(site.so2_lb_per_mwh),
        onsite_water_l=onsite, offsite_water_l=off(site.ewif_l_per_kwh),
        offsite_water_no_hydro_l=off(site.ewif_no_hydro_l_per_kwh),
    )
