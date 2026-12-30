-- ============================================================================
-- 01_schema_postgresql.sql
-- Ireland Housing, Rent & Labour Market Warehouse (CSO.ie Official Open Data)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS cso_dw;

CREATE TABLE IF NOT EXISTS cso_dw.fact_property_index (
    year_month     CHAR(7) NOT NULL,             -- YYYY-MM
    year           SMALLINT NOT NULL,
    property_group VARCHAR(80) NOT NULL,         -- National, Dublin, Ex-Dublin, etc.
    index_base2015 NUMERIC(8,2) NOT NULL,
    yoy_pct        NUMERIC(8,2),
    PRIMARY KEY (year_month, property_group)
);

CREATE TABLE IF NOT EXISTS cso_dw.fact_rent_annual (
    year           SMALLINT NOT NULL,
    county         VARCHAR(60) NOT NULL,
    bedrooms       VARCHAR(40) NOT NULL,
    property_type  VARCHAR(50) NOT NULL,
    avg_rent_eur   NUMERIC(10,2) NOT NULL,
    PRIMARY KEY (year, county, bedrooms, property_type)
);

CREATE TABLE IF NOT EXISTS cso_dw.fact_unemployment_monthly (
    year_month         CHAR(7) NOT NULL,
    year               SMALLINT NOT NULL,
    age_group          VARCHAR(30) NOT NULL,
    unemployment_rate  NUMERIC(6,2) NOT NULL,
    PRIMARY KEY (year_month, age_group)
);

CREATE TABLE IF NOT EXISTS cso_dw.fact_earnings_quarterly (
    quarter            CHAR(6) NOT NULL,         -- YYYYQn
    year               SMALLINT NOT NULL,
    sector             VARCHAR(100) NOT NULL,
    avg_weekly_eur     NUMERIC(10,2) NOT NULL,
    annualised_eur     NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (quarter, sector)
);
