-- ============================================================================
-- 02_ireland_analysis_queries.sql
-- Cross-dataset SQL: Dublin Affordability, ICT vs Retail Wages, Property Cycle
-- ============================================================================

-- 1. Annual Rent-to-Gross AND Rent-to-Net Take-Home Ratio (Irish 2025 PAYE + USC + PRSI)
WITH annual_earnings AS (
    SELECT
        year,
        sector,
        ROUND(AVG(avg_weekly_eur) * 52, 2) AS avg_annual_gross_eur
    FROM cso_dw.fact_earnings_quarterly
    WHERE sector IN (
        'All NACE economic sectors',
        'Information and communication (J)',
        'Financial and insurance activities (K)',
        'Professional, scientific and technical activities (M)',
        'Accommodation and food service activities (I)',
        'Wholesale and retail trade; repair of motor vehicles and motorcycles (G)'
    )
    GROUP BY year, sector
),
irish_tax_2025 AS (
    SELECT
        year,
        sector,
        avg_annual_gross_eur AS gross,
        -- PAYE (Single person, €44,000 SRCOP @ 20%/40%, €4,000 combined credits)
        GREATEST(
            0.0,
            LEAST(avg_annual_gross_eur, 44000.0) * 0.20
            + GREATEST(0.0, avg_annual_gross_eur - 44000.0) * 0.40
            - 4000.0
        ) AS paye_eur,
        -- USC (Exempt <= €13,000; 0.5% to €12,012; 2% to €27,382; 3% to €70,044; 8% above)
        CASE
            WHEN avg_annual_gross_eur <= 13000.0 THEN 0.0
            ELSE
                LEAST(avg_annual_gross_eur, 12012.0) * 0.005
                + GREATEST(0.0, LEAST(avg_annual_gross_eur, 27382.0) - 12012.0) * 0.02
                + GREATEST(0.0, LEAST(avg_annual_gross_eur, 70044.0) - 27382.0) * 0.03
                + GREATEST(0.0, avg_annual_gross_eur - 70044.0) * 0.08
        END AS usc_eur,
        -- PRSI Class A1 (Exempt <= €18,304/yr; 2025 blended rate 4.125%)
        CASE
            WHEN avg_annual_gross_eur <= 18304.0 THEN 0.0
            ELSE avg_annual_gross_eur * 0.04125
        END AS prsi_eur
    FROM annual_earnings
),
dublin_rent AS (
    SELECT year, avg_rent_eur AS monthly_rent_eur, avg_rent_eur * 12 AS annual_rent_eur
    FROM cso_dw.fact_rent_annual
    WHERE county = 'Dublin'
      AND bedrooms = 'All bedrooms'
      AND property_type = 'All property types'
)
SELECT
    r.year,
    t.sector,
    ROUND(r.monthly_rent_eur, 2)                                               AS dublin_monthly_rent_eur,
    ROUND(t.gross, 2)                                                          AS avg_annual_gross_eur,
    ROUND(t.gross - (t.paye_eur + t.usc_eur + t.prsi_eur), 2)                  AS est_annual_net_eur,
    ROUND(100.0 * r.annual_rent_eur / NULLIF(t.gross, 0), 1)                   AS rent_pct_of_gross_pay,
    ROUND(100.0 * r.annual_rent_eur / NULLIF(t.gross - (t.paye_eur + t.usc_eur + t.prsi_eur), 0), 1)
                                                                               AS rent_pct_of_net_pay
FROM dublin_rent r
JOIN irish_tax_2025 t ON r.year = t.year
ORDER BY r.year DESC, rent_pct_of_net_pay ASC;

-- 2. Dublin vs Outside Dublin Property Price Growth (Base 2015=100)
SELECT
    year,
    ROUND(AVG(CASE WHEN property_group = 'Dublin - all residential properties' THEN index_base2015 END), 1) AS dublin_rppi,
    ROUND(AVG(CASE WHEN property_group = 'National excluding Dublin - all residential properties' THEN index_base2015 END), 1) AS ex_dublin_rppi,
    ROUND(AVG(CASE WHEN property_group = 'National - all residential properties' THEN index_base2015 END), 1) AS national_rppi
FROM cso_dw.fact_property_index
GROUP BY year
ORDER BY year;

-- 3. Latest County Rent Ranking (All Bedrooms, All Property Types)
SELECT
    county,
    year,
    ROUND(avg_rent_eur, 2) AS avg_monthly_rent_eur,
    RANK() OVER (ORDER BY avg_rent_eur DESC) AS rent_rank
FROM cso_dw.fact_rent_annual
WHERE bedrooms = 'All bedrooms'
  AND property_type = 'All property types'
  AND year = (SELECT MAX(year) FROM cso_dw.fact_rent_annual)
ORDER BY avg_monthly_rent_eur DESC;
