-- BUSINESS QUESTION 7 (part b): Do outcomes differ by why the case was filed?
-- Cases filed in 2023-2024 and disposed when read; share of each cause's cases by outcome.
SELECT c.cause_name, c.fault_group, d.outcome_name,
       SUM(o.cases) AS cases,
       ROUND(100.0 * SUM(o.cases) / SUM(SUM(o.cases)) OVER (PARTITION BY c.cause_name), 1) AS share_of_cause_pct
FROM fact_case_outcomes o
JOIN dim_filing_cause c USING (cause_key)
JOIN dim_case_outcome d USING (outcome_key)
WHERE o.year_key IN (2023, 2024) AND c.cause_name <> 'Unknown/Other'
GROUP BY c.cause_key, c.cause_name, c.fault_group, d.outcome_key, d.outcome_name
ORDER BY c.cause_key, d.outcome_key;
