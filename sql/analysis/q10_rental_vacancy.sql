-- BUSINESS QUESTION 10: Do tighter rental markets have higher eviction filing rates?
-- Towns with 500+ renter households grouped by rental vacancy rate (ACS 2020-2024).
WITH t AS (
    SELECT *, NTILE(4) OVER (ORDER BY rental_vacancy_rate_pct, town_name) AS vacancy_quartile
    FROM vw_town_profile
    WHERE renter_households >= 500 AND rental_vacancy_rate_pct IS NOT NULL
)
SELECT vacancy_quartile,
       COUNT(*)                         AS towns,
       MIN(rental_vacancy_rate_pct)     AS vacancy_from_pct,
       MAX(rental_vacancy_rate_pct)     AS vacancy_to_pct,
       ROUND(AVG(poverty_rate_pct), 1)  AS avg_poverty_rate_pct,
       ROUND(1000.0 * SUM(avg_annual_filings_2024_25) / SUM(renter_households), 1) AS pooled_filings_per_1000_renters
FROM t
GROUP BY vacancy_quartile
ORDER BY vacancy_quartile;
