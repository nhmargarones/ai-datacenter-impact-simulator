-- AI Data Center Impact Simulator: MySQL schema (Phase 1a)
-- Based on the "Database tables" section of the project brief.
-- Changes from the brief are marked "CHANGE:" with the reason.
-- Map polygons stay as files in data/boundaries/; MySQL holds attributes.

CREATE TABLE IF NOT EXISTS grid_subregions (
    subregion_code      VARCHAR(8)   NOT NULL PRIMARY KEY,  -- eGRID code, e.g. NWPP
    name                VARCHAR(100) NOT NULL,
    co2e_lb_per_mwh     DECIMAL(10,3),   -- eGRID SRC2ERTA (total output CO2e rate)
    nox_lb_per_mwh      DECIMAL(10,4),   -- eGRID SRNOXRTA
    so2_lb_per_mwh      DECIMAL(10,4),   -- eGRID SRSO2RTA
    renewable_pct       DECIMAL(6,3),    -- eGRID SRTRPR (total renewables incl. hydro), percent
    nonhydro_renewable_pct DECIMAL(6,3), -- CHANGE: eGRID SRTHPR, useful for factor 5
    annual_gen_mwh      DECIMAL(16,1),   -- CHANGE: eGRID SRNGENAN, for context
    data_year           SMALLINT NOT NULL,
    source              VARCHAR(255) NOT NULL
);

-- CHANGE: new helper table. How much of each eGRID subregion's generation
-- comes from each balancing authority (from eGRID plant data). Used to turn
-- Berkeley Lab's balancing-authority water factors into subregion factors.
CREATE TABLE IF NOT EXISTS subregion_ba_mix (
    subregion_code  VARCHAR(8)  NOT NULL,
    ba_code         VARCHAR(10) NOT NULL,
    gen_mwh         DECIMAL(16,1) NOT NULL,
    gen_share       DECIMAL(8,6)  NOT NULL,   -- 0..1 within the subregion
    data_year       SMALLINT NOT NULL,
    PRIMARY KEY (subregion_code, ba_code),
    FOREIGN KEY (subregion_code) REFERENCES grid_subregions(subregion_code)
);

CREATE TABLE IF NOT EXISTS water_basins (
    basin_id        BIGINT       NOT NULL PRIMARY KEY,  -- Aqueduct pfaf_id (HydroBASINS level 6)
    bws_raw         DECIMAL(12,6),   -- baseline water stress, withdrawals / available supply
    bws_score       DECIMAL(6,4),    -- 0 (low) .. 5 (extremely high)
    bws_cat         TINYINT,         -- -1 arid & low use, 0..4
    bws_label       VARCHAR(40),
    bws_m01 DECIMAL(6,4), bws_m02 DECIMAL(6,4), bws_m03 DECIMAL(6,4),
    bws_m04 DECIMAL(6,4), bws_m05 DECIMAL(6,4), bws_m06 DECIMAL(6,4),
    bws_m07 DECIMAL(6,4), bws_m08 DECIMAL(6,4), bws_m09 DECIMAL(6,4),
    bws_m10 DECIMAL(6,4), bws_m11 DECIMAL(6,4), bws_m12 DECIMAL(6,4),  -- monthly bws_score
    source          VARCHAR(255) NOT NULL
);

-- CHANGE: primary key is (region_type, region_code) instead of region_code,
-- because we store balancing-authority factors AND derived subregion factors.
CREATE TABLE IF NOT EXISTS water_factors (
    region_type         VARCHAR(20) NOT NULL,   -- 'balancing_authority' or 'egrid_subregion'
    region_code         VARCHAR(10) NOT NULL,
    ewif_l_per_kwh      DECIMAL(10,4),          -- water CONSUMED per kWh used (hydro evaporation
                                                --   counted for primary-purpose hydro reservoirs)
    ewif_no_hydro_l_per_kwh DECIMAL(10,4),      -- CHANGE: same, but hydro evaporation set to zero
    withdrawal_l_per_kwh DECIMAL(10,4),         -- CHANGE: water WITHDRAWN per kWh used
    coverage_pct        DECIMAL(6,2),           -- CHANGE: subregion rows only, % of generation
                                                --   whose BA had a Berkeley Lab factor
    data_year           SMALLINT,
    source              VARCHAR(255) NOT NULL,
    PRIMARY KEY (region_type, region_code)
);

-- CHANGE: new table. Monthly water factors (feeds factor 4, seasonal cooling).
CREATE TABLE IF NOT EXISTS water_factors_monthly (
    region_type     VARCHAR(20) NOT NULL,
    region_code     VARCHAR(10) NOT NULL,
    month           TINYINT     NOT NULL,
    ewif_l_per_kwh  DECIMAL(10,4),
    PRIMARY KEY (region_type, region_code, month)
);

CREATE TABLE IF NOT EXISTS electricity_prices (
    state                    CHAR(2) NOT NULL PRIMARY KEY,
    industrial_cents_per_kwh DECIMAL(8,3) NOT NULL,
    year                     SMALLINT NOT NULL,
    source                   VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS candidate_sites (
    site_id         INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    layer           CHAR(1),          -- CHANGE: 'A' = data center market, 'B' = grid-region representative
    why             VARCHAR(255),     -- CHANGE: reason included + source
    geocode_source  VARCHAR(255),     -- CHANGE: where lat/lon came from
    lat             DECIMAL(9,6) NOT NULL,
    lon             DECIMAL(9,6) NOT NULL,
    subregion_code  VARCHAR(8),
    basin_id        BIGINT,
    FOREIGN KEY (subregion_code) REFERENCES grid_subregions(subregion_code),
    FOREIGN KEY (basin_id) REFERENCES water_basins(basin_id)
);

CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id     INT AUTO_INCREMENT PRIMARY KEY,
    lat             DECIMAL(9,6) NOT NULL,
    lon             DECIMAL(9,6) NOT NULL,
    it_mw           DECIMAL(10,2) NOT NULL,
    utilization     DECIMAL(5,4) NOT NULL,
    pue             DECIMAL(5,3) NOT NULL,
    wue             DECIMAL(6,3) NOT NULL,
    cooling_type    VARCHAR(20)  NOT NULL,
    subregion_code  VARCHAR(8),
    basin_id        BIGINT,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (subregion_code) REFERENCES grid_subregions(subregion_code),
    FOREIGN KEY (basin_id) REFERENCES water_basins(basin_id)
);

CREATE TABLE IF NOT EXISTS results (
    scenario_id     INT NOT NULL PRIMARY KEY,
    it_mwh          DECIMAL(16,1),
    total_mwh       DECIMAL(16,1),
    cost_usd        DECIMAL(16,2),
    co2e_tonnes     DECIMAL(16,1),
    nox_tonnes      DECIMAL(14,2),   -- CHANGE: brief asks to report NOx/SO2
    so2_tonnes      DECIMAL(14,2),
    onsite_water_l  DECIMAL(20,1),
    offsite_water_l DECIMAL(20,1),
    peak_load_share DECIMAL(8,6),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(scenario_id)
);

CREATE TABLE IF NOT EXISTS monthly_results (
    scenario_id INT NOT NULL,
    month       TINYINT NOT NULL,
    wue         DECIMAL(6,3),
    pue         DECIMAL(5,3),
    water_l     DECIMAL(20,1),
    mwh         DECIMAL(16,1),
    PRIMARY KEY (scenario_id, month),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(scenario_id)
);

-- CHANGE (Phase 2c): census tracts with population and income, for the
-- community profile (population within 10 / 25 miles of the pin).
CREATE TABLE IF NOT EXISTS census_tracts (
    geoid              CHAR(11) NOT NULL PRIMARY KEY,
    state              CHAR(2)  NOT NULL,
    lat                DECIMAL(9,6) NOT NULL,   -- Gazetteer internal point
    lon                DECIMAL(10,6) NOT NULL,
    population         INT,                     -- ACS B01003
    median_hh_income   INT,                     -- ACS B19013, dollars (NULL if suppressed)
    INDEX (lat, lon)
);

-- CHANGE (Phase 3a): each grid operator's hourly demand summary, for the
-- "share of regional peak load" context metric in factor 1.
CREATE TABLE IF NOT EXISTS ba_load (
    ba_code     VARCHAR(10) NOT NULL PRIMARY KEY,
    year        SMALLINT NOT NULL,
    peak_mw     DECIMAL(10,1),     -- highest hourly demand of the year
    p99_mw      DECIMAL(10,1),     -- 99th percentile hour (less sensitive to bad data)
    mean_mw     DECIMAL(10,1),
    hours       SMALLINT,
    source      VARCHAR(255) NOT NULL
);

-- CHANGE (Phase 2c): environmental burden from archived EJScreen 2.3 (2024
-- data, frozen). National percentiles 0-100 per census tract.
CREATE TABLE IF NOT EXISTS ej_tracts (
    geoid               CHAR(11) NOT NULL PRIMARY KEY,
    pct_demog_index     DECIMAL(5,1),   -- P_DEMOGIDX_2: low income + people of color
    pct_supp_demog_index DECIMAL(5,1),  -- P_DEMOGIDX_5: supplemental demographic index
    pct_pm25            DECIMAL(5,1),   -- P_PM25: fine particulate matter
    pct_ozone           DECIMAL(5,1),   -- P_OZONE
    pct_diesel_pm       DECIMAL(5,1),   -- P_DSLPM
    pct_traffic         DECIMAL(5,1),   -- P_PTRAF: traffic proximity
    pct_no2             DECIMAL(5,1),   -- P_NO2
    pct_ej_pm25         DECIMAL(5,1)    -- P_D2_PM25: EJ index for PM2.5
);
