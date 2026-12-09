-- BUSINESS QUESTION 9: Are filings back to their pre-pandemic level, and where?
-- Roll the town history up to counties (and the state) with the star schema; both periods come
-- from the same source (outcome reports), so they were counted the same way.
SELECT COALESCE(county_name, 'Massachusetts (all located filings)') AS area,
       ROUND(SUM(avg_filings_2018_19))   AS avg_filings_2018_19,
       SUM(filings_2020)                 AS filings_2020,
       ROUND(SUM(avg_filings_2023_24))   AS avg_filings_2023_24,
       ROUND(100.0 * (SUM(avg_filings_2023_24) - SUM(avg_filings_2018_19)) / SUM(avg_filings_2018_19), 1) AS pct_change_vs_2018_19,
       ROUND(1000.0 * SUM(avg_filings_2023_24) / SUM(renter_households), 1) AS per_1000_renters_2023_24
FROM vw_town_long_run
GROUP BY ROLLUP (county_name)
ORDER BY county_name IS NULL, pct_change_vs_2018_19 DESC, area;
