-- BUSINESS QUESTION 4
-- Why are evictions filed? Share of statewide filings by initiating cause, 2021-2025.
-- Decision supported: if non-payment dominates, rental assistance (RAFT) and the c.239 s.15
-- continuance are the most relevant prevention tools for the AI assistant to explain.
SELECT f.year_key AS year,
       c.cause_name,
       c.fault_group,
       f.filings,
       ROUND(100.0 * f.filings / SUM(f.filings) OVER (PARTITION BY f.year_key), 1) AS share_pct
FROM fact_statewide_filings_by_cause f
JOIN dim_filing_cause c USING (cause_key)
ORDER BY year, f.filings DESC, c.cause_name;
