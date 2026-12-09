-- BUSINESS QUESTION 2 (part b): correlation of town filing rate with each affordability,
-- rental-market and housing-stock measure (towns with 500+ renter households). Correlation is not causation.
-- `towns` counts only towns where BOTH values are published (REGR_COUNT skips missing Census values).
WITH t AS (SELECT * FROM vw_town_profile WHERE renter_households >= 500)
SELECT 'Share of renters cost-burdened (30%+)' AS affordability_measure,
       ROUND(CORR(filing_rate_per_1000_renters, rent_burden_30plus_pct), 3) AS pearson_r,
       REGR_COUNT(filing_rate_per_1000_renters, rent_burden_30plus_pct) AS towns FROM t
UNION ALL
SELECT 'Share of renters severely burdened (50%+)', ROUND(CORR(filing_rate_per_1000_renters, rent_burden_50plus_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, rent_burden_50plus_pct) FROM t
UNION ALL
SELECT 'Median renter household income', ROUND(CORR(filing_rate_per_1000_renters, median_renter_income), 3),
       REGR_COUNT(filing_rate_per_1000_renters, median_renter_income) FROM t
UNION ALL
SELECT 'Median gross rent', ROUND(CORR(filing_rate_per_1000_renters, median_gross_rent), 3),
       REGR_COUNT(filing_rate_per_1000_renters, median_gross_rent) FROM t
UNION ALL
SELECT 'Ratio of medians (12 x median rent / median renter income)', ROUND(CORR(filing_rate_per_1000_renters, rent_to_income_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, rent_to_income_pct) FROM t
UNION ALL
SELECT 'Median rent as % of household income (Census B25071)', ROUND(CORR(filing_rate_per_1000_renters, median_rent_pct_of_income), 3),
       REGR_COUNT(filing_rate_per_1000_renters, median_rent_pct_of_income) FROM t
UNION ALL
SELECT 'Poverty rate', ROUND(CORR(filing_rate_per_1000_renters, poverty_rate_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, poverty_rate_pct) FROM t
UNION ALL
SELECT 'Rental vacancy rate', ROUND(CORR(filing_rate_per_1000_renters, rental_vacancy_rate_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, rental_vacancy_rate_pct) FROM t
UNION ALL
SELECT 'Renter homes in single-family buildings', ROUND(CORR(filing_rate_per_1000_renters, renter_units_single_family_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, renter_units_single_family_pct) FROM t
UNION ALL
SELECT 'Renter homes in 20+ unit buildings', ROUND(CORR(filing_rate_per_1000_renters, renter_units_20plus_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, renter_units_20plus_pct) FROM t
UNION ALL
SELECT 'Renter homes built 1980 or later', ROUND(CORR(filing_rate_per_1000_renters, renter_units_built_1980_later_pct), 3),
       REGR_COUNT(filing_rate_per_1000_renters, renter_units_built_1980_later_pct) FROM t;
