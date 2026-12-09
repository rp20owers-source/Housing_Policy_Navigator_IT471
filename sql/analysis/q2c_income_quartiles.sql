-- BUSINESS QUESTION 2 (part c): filing rate by renter-income quartile (towns with 500+ renter households)
WITH t AS (
    SELECT *, NTILE(4) OVER (ORDER BY median_renter_income, town_name) AS income_quartile
    FROM vw_town_profile
    WHERE renter_households >= 500 AND median_renter_income IS NOT NULL
)
SELECT income_quartile,
       COUNT(*)                         AS towns,
       MIN(median_renter_income)        AS income_from,
       MAX(median_renter_income)        AS income_to,
       ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1) AS pooled_filings_per_1000_renters
FROM t
GROUP BY income_quartile
ORDER BY income_quartile;
