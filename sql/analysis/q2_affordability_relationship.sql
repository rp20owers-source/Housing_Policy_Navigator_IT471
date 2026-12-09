-- BUSINESS QUESTION 2 (the proposal's research question)
-- How are eviction filing rates related to housing affordability?
-- Towns are split into four equal groups (quartiles) by the share of renters who are cost-burdened
-- (pay 30%+ of income on rent). Pooled rate = total filings / total renter households in the group.
-- Towns with fewer than 500 renter households are excluded.
WITH t AS (
    SELECT *, NTILE(4) OVER (ORDER BY rent_burden_30plus_pct, town_name) AS burden_quartile
    FROM vw_town_profile
    WHERE renter_households >= 500 AND rent_burden_30plus_pct IS NOT NULL
)
SELECT burden_quartile,
       COUNT(*)                                    AS towns,
       MIN(rent_burden_30plus_pct)                 AS burden_from_pct,
       MAX(rent_burden_30plus_pct)                 AS burden_to_pct,
       ROUND(AVG(median_renter_income), 0)         AS avg_median_renter_income,
       ROUND(AVG(median_gross_rent), 0)            AS avg_median_rent,
       ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1) AS pooled_filings_per_1000_renters,
       ROUND(MEDIAN(filing_rate_per_1000_renters), 1) AS median_town_rate
FROM t
GROUP BY burden_quartile
ORDER BY burden_quartile;
