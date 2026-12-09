-- BUSINESS QUESTION 7: How do eviction cases end, and has that changed since before the pandemic?
-- Share of disposed cases by outcome for each filing year (statewide outcome reports, 2018-2024).
SELECT o.year_key AS year, y.era, d.outcome_name,
       SUM(o.cases) AS cases,
       ROUND(100.0 * SUM(o.cases) / SUM(SUM(o.cases)) OVER (PARTITION BY o.year_key), 1) AS share_of_disposed_pct
FROM fact_case_outcomes o
JOIN dim_case_outcome d USING (outcome_key)
JOIN dim_year y USING (year_key)
GROUP BY o.year_key, y.era, d.outcome_key, d.outcome_name
ORDER BY year, d.outcome_key;
