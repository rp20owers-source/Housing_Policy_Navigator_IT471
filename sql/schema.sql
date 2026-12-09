-- Housing Policy Navigator - DuckDB data warehouse (star schema)
-- IT471 | Team: Hamid Vahidi, Ryan Powers, Sabrina Soltani, Natalie Chan
--
-- Grain of every fact table is stated before its columns.
-- Dimensions are conformed: fact tables share dim_municipality, dim_county, dim_year and dim_filing_cause.
-- Two eviction subject areas share them: FILINGS (yearly filing reports, 2021-2025) and
-- OUTCOMES (annual outcome reports that re-read each year's cases ~18 months later, 2018-2024).

-- =============================================================== DIMENSIONS
CREATE TABLE dim_county (
    county_key      INTEGER PRIMARY KEY,
    county_name     VARCHAR NOT NULL UNIQUE          -- e.g. 'Hampden'
);

CREATE TABLE dim_municipality (
    municipality_key    INTEGER PRIMARY KEY,
    town_name           VARCHAR NOT NULL UNIQUE,     -- legal city/town name (351 rows)
    town_type           VARCHAR NOT NULL,            -- city | town | city (town form)
    county_key          INTEGER NOT NULL REFERENCES dim_county(county_key),
    census_geoid        VARCHAR NOT NULL UNIQUE,     -- Census county-subdivision GEOID
    size_band           VARCHAR NOT NULL,            -- population band (derived)
    mapc_community_type VARCHAR                      -- MAPC typology (Greater Boston towns only, else NULL)
);

CREATE TABLE dim_year (
    year_key        INTEGER PRIMARY KEY,             -- calendar year of filing, e.g. 2025
    period_start    DATE NOT NULL,
    period_end      DATE NOT NULL,
    era             VARCHAR NOT NULL,                -- pre-pandemic baseline (2018-19) | pandemic moratorium year (2020)
                                                     -- | pandemic recovery period (2021-22) | recent period (2023-25)
    has_filing_report   BOOLEAN NOT NULL,            -- a yearly filings report exists (2021-2025)
    has_outcome_report  BOOLEAN NOT NULL             -- an annual outcome report exists (2018-2024)
);

CREATE TABLE dim_filing_cause (
    cause_key       INTEGER PRIMARY KEY,
    cause_name      VARCHAR NOT NULL UNIQUE,         -- Non-payment | Cause | No Fault | Foreclosure | Unknown/Other
    fault_group     VARCHAR NOT NULL                 -- tenant-fault | no-fault | other
);

CREATE TABLE dim_case_outcome (
    outcome_key         INTEGER PRIMARY KEY,
    outcome_name        VARCHAR NOT NULL UNIQUE,     -- Mediated | Dismissed | Defaulted | Heard | Other
    court_record_terms  VARCHAR NOT NULL,            -- docket entries the source groups into this outcome
    tenant_meaning      VARCHAR NOT NULL             -- what it usually means for the tenant, in plain words
);

CREATE TABLE dim_policy_topic (
    topic_key       INTEGER PRIMARY KEY,
    topic_name      VARCHAR NOT NULL UNIQUE,
    topic_label     VARCHAR NOT NULL
);

-- =============================================================== FACTS
-- GRAIN: one municipality x one calendar year (eviction cases filed, allocated to a legal town)
CREATE TABLE fact_eviction_filings (
    municipality_key    INTEGER NOT NULL REFERENCES dim_municipality(municipality_key),
    year_key            INTEGER NOT NULL REFERENCES dim_year(year_key),
    filings             INTEGER NOT NULL CHECK (filings >= 0),
    source_place_names  INTEGER NOT NULL,            -- how many raw place names were rolled up
    PRIMARY KEY (municipality_key, year_key)
);

-- GRAIN: one municipality x one ACS release (housing cost and income snapshot)
CREATE TABLE fact_housing_affordability (
    municipality_key        INTEGER NOT NULL REFERENCES dim_municipality(municipality_key),
    acs_release             VARCHAR NOT NULL,        -- 'ACS 2020-2024 5-year'
    population              INTEGER,
    occupied_households     INTEGER,
    renter_households       INTEGER,
    renter_share_pct        DOUBLE,
    median_gross_rent       DOUBLE,                  -- dollars / month
    median_renter_income    DOUBLE,                  -- dollars / year (renter households)
    rent_burden_30plus_pct  DOUBLE,                  -- % renters paying 30%+ of income on rent
    rent_burden_50plus_pct  DOUBLE,                  -- % renters paying 50%+ (severe burden)
    rent_to_income_pct      DOUBLE,                  -- ratio of medians: 12 x median rent / median renter income
    median_rent_pct_of_income DOUBLE,                -- Census B25071: median of each renter's own rent/income %
    median_household_income DOUBLE,                  -- dollars / year (all households)
    poverty_rate_pct        DOUBLE,                  -- % of people below the poverty line
    housing_units           INTEGER,                 -- all housing units, occupied or vacant
    vacant_for_rent         INTEGER,                 -- vacant units on the market for rent
    rental_vacancy_rate_pct DOUBLE,                  -- vacant for rent / (renter-occupied + for rent + rented not occupied)
    renter_units_single_family_pct DOUBLE,           -- % of renter-occupied homes in 1-unit buildings (detached or attached), B25032
    renter_units_2to4_pct   DOUBLE,                  -- % of renter-occupied homes in 2-4 unit buildings (two- and three-deckers), B25032
    renter_units_20plus_pct DOUBLE,                  -- % of renter-occupied homes in buildings with 20+ units, B25032
    renter_units_built_1980_later_pct DOUBLE,        -- % of renter-occupied homes in buildings built 1980 or later, B25036
    PRIMARY KEY (municipality_key, acs_release)
);

-- GRAIN: one county x one calendar year (county table published with the filings data)
CREATE TABLE fact_county_filings (
    county_key      INTEGER NOT NULL REFERENCES dim_county(county_key),
    year_key        INTEGER NOT NULL REFERENCES dim_year(year_key),
    filings         INTEGER NOT NULL CHECK (filings >= 0),
    PRIMARY KEY (county_key, year_key)
);

-- GRAIN: one county x one ACS release
CREATE TABLE fact_county_affordability (
    county_key              INTEGER NOT NULL REFERENCES dim_county(county_key),
    acs_release             VARCHAR NOT NULL,
    renter_households       INTEGER,
    median_gross_rent       DOUBLE,
    median_renter_income    DOUBLE,
    rent_burden_30plus_pct  DOUBLE,
    rent_burden_50plus_pct  DOUBLE,
    median_rent_pct_of_income DOUBLE,
    median_household_income DOUBLE,
    poverty_rate_pct        DOUBLE,
    rental_vacancy_rate_pct DOUBLE,
    renter_units_single_family_pct DOUBLE,
    renter_units_2to4_pct   DOUBLE,
    renter_units_20plus_pct DOUBLE,
    renter_units_built_1980_later_pct DOUBLE,
    PRIMARY KEY (county_key, acs_release)
);

-- GRAIN: one filing cause x one calendar year (statewide)
CREATE TABLE fact_statewide_filings_by_cause (
    cause_key       INTEGER NOT NULL REFERENCES dim_filing_cause(cause_key),
    year_key        INTEGER NOT NULL REFERENCES dim_year(year_key),
    filings         INTEGER NOT NULL CHECK (filings >= 0),
    PRIMARY KEY (cause_key, year_key)
);

-- GRAIN: one year x one reason a filing could not be assigned to a town (data-quality fact)
CREATE TABLE fact_unallocated_filings (
    year_key        INTEGER NOT NULL REFERENCES dim_year(year_key),
    reason          VARCHAR NOT NULL,                -- missing | invalid | ambiguous | out_of_state
    filings         INTEGER NOT NULL,
    PRIMARY KEY (year_key, reason)
);

-- --------------------------------------------------------------- OUTCOMES subject area (2018-2024)
-- GRAIN: one municipality x one filing year, as counted in that year's outcome report.
-- A second, later read of the same court records: 96-99% of cases carry a location (vs 75-95% in the
-- filing reports), so this is the table for long-run (pre-pandemic vs recent) town comparisons.
CREATE TABLE fact_town_filings_history (
    municipality_key    INTEGER NOT NULL REFERENCES dim_municipality(municipality_key),
    year_key            INTEGER NOT NULL REFERENCES dim_year(year_key),
    filings             INTEGER NOT NULL CHECK (filings >= 0),
    source_place_names  INTEGER NOT NULL,
    PRIMARY KEY (municipality_key, year_key)
);

-- GRAIN: one filing year x one filing cause x one outcome (statewide, cases disposed when read)
CREATE TABLE fact_case_outcomes (
    year_key        INTEGER NOT NULL REFERENCES dim_year(year_key),
    cause_key       INTEGER NOT NULL REFERENCES dim_filing_cause(cause_key),
    outcome_key     INTEGER NOT NULL REFERENCES dim_case_outcome(outcome_key),
    cases           INTEGER NOT NULL CHECK (cases >= 0),
    PRIMARY KEY (year_key, cause_key, outcome_key)
);

-- GRAIN: one filing year x party role x party type x representation status (statewide, all cases)
CREATE TABLE fact_case_representation (
    year_key        INTEGER NOT NULL REFERENCES dim_year(year_key),
    party_role      VARCHAR NOT NULL CHECK (party_role IN ('plaintiff', 'defendant')),   -- landlord | tenant side
    party_type      VARCHAR NOT NULL CHECK (party_type IN ('corporate entity', 'natural person')),
    has_attorney    BOOLEAN NOT NULL,
    cases           INTEGER NOT NULL CHECK (cases >= 0),
    PRIMARY KEY (year_key, party_role, party_type, has_attorney)
);

-- GRAIN: one filing year x one filing cause (money judgments with a recorded dollar amount)
CREATE TABLE fact_judgments_by_cause (
    year_key                INTEGER NOT NULL REFERENCES dim_year(year_key),
    cause_key               INTEGER NOT NULL REFERENCES dim_filing_cause(cause_key),
    judgments_with_amount   INTEGER NOT NULL,
    total_amount_usd        BIGINT NOT NULL,
    avg_amount_usd          INTEGER NOT NULL,
    max_amount_usd          INTEGER NOT NULL,
    PRIMARY KEY (year_key, cause_key)
);

-- GRAIN: one filing year (case-level totals printed in each outcome report)
CREATE TABLE fact_outcome_year_summary (
    year_key                INTEGER PRIMARY KEY REFERENCES dim_year(year_key),
    total_cases             INTEGER NOT NULL,
    disposed_cases          INTEGER NOT NULL,    -- concluded when the report was read
    not_disposed_cases      INTEGER NOT NULL,    -- still open (or left open by clerical error)
    judgments_entered       INTEGER NOT NULL,    -- judgment with a dollar amount
    judgments_inferred      INTEGER NOT NULL,    -- judgment inferred from the docket, no amount
    no_judgment             INTEGER NOT NULL,
    judgments_for_plaintiff INTEGER NOT NULL,
    judgments_for_defendant INTEGER NOT NULL,
    judgments_party_unknown INTEGER NOT NULL
);

-- NOTE: questions asked in the app are logged to a separate file (warehouse/assistant_log.duckdb,
-- table fact_assistant_question, grain = one question; no question text or personal data stored)
-- so the dashboard can open this warehouse READ-ONLY.

-- =============================================================== KNOWLEDGE BASE (AI assistant)
-- GRAIN: one verified excerpt of one official source section
CREATE TABLE policy_section (
    section_id              VARCHAR PRIMARY KEY,
    topic_key               INTEGER NOT NULL REFERENCES dim_policy_topic(topic_key),
    jurisdiction            VARCHAR NOT NULL,        -- Massachusetts | Boston
    title                   VARCHAR NOT NULL,
    publisher               VARCHAR NOT NULL,
    url                     VARCHAR NOT NULL,
    section_locator         VARCHAR NOT NULL,
    excerpt                 VARCHAR NOT NULL,        -- verbatim, verified during ETL
    plain_language_summary  VARCHAR NOT NULL,        -- AI-drafted, reviewed against the source and accepted
    conditions              VARCHAR,                 -- '|' separated
    keywords                VARCHAR,
    source_sha256           VARCHAR NOT NULL,
    retrieved_at            VARCHAR NOT NULL,
    review_status           VARCHAR NOT NULL
);

-- =============================================================== REFERENCE / AUDIT
-- Independent cross-check source: MAPC (Trial Court data), Jan-Jun 2022, Greater Boston towns
CREATE TABLE ref_mapc_filings_2022h1 (
    municipality_key        INTEGER REFERENCES dim_municipality(municipality_key),
    place_name              VARCHAR NOT NULL,
    community_type          VARCHAR,
    filings_2022h1          INTEGER,
    renter_units            INTEGER,
    filing_rate_per_1000    DOUBLE
);

CREATE TABLE etl_reconciliation (
    year_key                INTEGER PRIMARY KEY,
    total_cases_reported    INTEGER,
    parsed_place_total      INTEGER,
    allocated_to_towns      INTEGER,
    unallocated             INTEGER,
    difference_vs_page_total INTEGER,
    pct_allocated           DOUBLE
);

-- Same proof for the outcome reports' town table (one row per report year)
CREATE TABLE etl_reconciliation_outcome_reports (
    year_key                INTEGER PRIMARY KEY REFERENCES dim_year(year_key),
    total_cases_reported    INTEGER,
    parsed_place_total      INTEGER,
    allocated_to_towns      INTEGER,
    unallocated             INTEGER,
    difference_vs_page_total INTEGER,
    pct_allocated           DOUBLE
);

-- =============================================================== ANALYTICAL VIEWS
-- Filing rate per 1,000 renter households (denominator = ACS renter households)
CREATE VIEW vw_town_year_rates AS
SELECT m.town_name, c.county_name, m.town_type, m.size_band, f.year_key AS year,
       f.filings, a.renter_households,
       ROUND(1000.0 * f.filings / NULLIF(a.renter_households, 0), 1) AS filings_per_1000_renters
FROM fact_eviction_filings f
JOIN dim_municipality m USING (municipality_key)
JOIN dim_county c USING (county_key)
JOIN fact_housing_affordability a USING (municipality_key);

-- One row per town: 2-year (2024-2025) average filings joined to affordability.
-- 2024-25 is used because 92-95% of filings in those years name a location (vs 75-81% in 2021-23),
-- so town and county rates are not distorted by the earlier years' missing locations.
CREATE VIEW vw_town_profile AS
WITH recent AS (
    SELECT municipality_key, SUM(filings) / 2.0 AS avg_annual_filings
    FROM fact_eviction_filings WHERE year_key BETWEEN 2024 AND 2025
    GROUP BY municipality_key
)
SELECT m.town_name, c.county_name, m.town_type, m.size_band, m.mapc_community_type,
       a.population, a.renter_households, a.renter_share_pct, a.median_gross_rent,
       a.median_renter_income, a.rent_burden_30plus_pct, a.rent_burden_50plus_pct, a.rent_to_income_pct,
       a.median_rent_pct_of_income, a.median_household_income, a.poverty_rate_pct, a.rental_vacancy_rate_pct,
       a.renter_units_single_family_pct, a.renter_units_2to4_pct, a.renter_units_20plus_pct,
       a.renter_units_built_1980_later_pct,
       COALESCE(r.avg_annual_filings, 0) AS avg_annual_filings_2024_25,
       ROUND(1000.0 * COALESCE(r.avg_annual_filings, 0) / NULLIF(a.renter_households, 0), 1) AS filing_rate_per_1000_renters
FROM dim_municipality m
JOIN dim_county c USING (county_key)
JOIN fact_housing_affordability a USING (municipality_key)
LEFT JOIN recent r USING (municipality_key);

-- One row per town: long-run comparison inside ONE source (the outcome reports), so both periods
-- were counted the same way: pre-pandemic 2018-19 average vs recent 2023-24 average.
CREATE VIEW vw_town_long_run AS
WITH h AS (
    SELECT municipality_key,
           SUM(CASE WHEN year_key IN (2018, 2019) THEN filings ELSE 0 END) / 2.0 AS avg_filings_2018_19,
           SUM(CASE WHEN year_key = 2020 THEN filings ELSE 0 END)                AS filings_2020,
           SUM(CASE WHEN year_key IN (2023, 2024) THEN filings ELSE 0 END) / 2.0 AS avg_filings_2023_24
    FROM fact_town_filings_history GROUP BY municipality_key
)
SELECT m.town_name, c.county_name, m.size_band, a.renter_households,
       COALESCE(h.avg_filings_2018_19, 0) AS avg_filings_2018_19,
       COALESCE(h.filings_2020, 0)        AS filings_2020,
       COALESCE(h.avg_filings_2023_24, 0) AS avg_filings_2023_24,
       ROUND(100.0 * (h.avg_filings_2023_24 - h.avg_filings_2018_19) / NULLIF(h.avg_filings_2018_19, 0), 1) AS pct_change_vs_2018_19
FROM dim_municipality m
JOIN dim_county c USING (county_key)
JOIN fact_housing_affordability a USING (municipality_key)
LEFT JOIN h USING (municipality_key);
