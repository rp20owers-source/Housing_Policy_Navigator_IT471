-- BUSINESS QUESTION 1 (part b): How concentrated are filings? Share of allocated 2024-2025 filings
-- held by the 10 towns with the most filings, versus their share of renter households.
WITH ranked AS (
    SELECT town_name, avg_annual_filings_2024_25 AS f, renter_households AS r,
           ROW_NUMBER() OVER (ORDER BY avg_annual_filings_2024_25 DESC, town_name) AS rnk
    FROM vw_town_profile
)
SELECT CASE WHEN rnk <= 10 THEN 'Top 10 towns by filings' ELSE 'All other towns (341)' END AS town_group,
       STRING_AGG(CASE WHEN rnk <= 10 THEN town_name END, ', ' ORDER BY rnk) AS towns,
       ROUND(SUM(f), 0)                              AS avg_annual_filings,
       ROUND(100.0 * SUM(f) / (SELECT SUM(f) FROM ranked), 1) AS share_of_filings_pct,
       ROUND(100.0 * SUM(r) / (SELECT SUM(r) FROM ranked), 1) AS share_of_renter_households_pct
FROM ranked
GROUP BY 1
ORDER BY 1 DESC;
