-- DATA-QUALITY CHECK: filings that could not be assigned to a single town, by reason and year.
SELECT year_key AS year, reason, filings,
       ROUND(100.0 * filings / (SELECT total_cases_reported FROM etl_reconciliation r WHERE r.year_key = u.year_key), 1) AS pct_of_year
FROM fact_unallocated_filings u
ORDER BY year, filings DESC, reason;
