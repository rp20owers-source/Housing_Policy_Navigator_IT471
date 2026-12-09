-- BUSINESS QUESTION 3 (part b): statewide total filings per year (all cases on the source page),
-- with year-over-year change and the share that could be assigned to a town.
SELECT r.year_key AS year,
       r.total_cases_reported AS statewide_filings,
       ROUND(100.0 * (r.total_cases_reported - LAG(r.total_cases_reported) OVER (ORDER BY r.year_key))
             / LAG(r.total_cases_reported) OVER (ORDER BY r.year_key), 1) AS change_vs_prior_year_pct,
       r.pct_allocated AS pct_assigned_to_a_town
FROM etl_reconciliation r
ORDER BY year;
