-- BUSINESS QUESTION 9 (part b): Which communities moved most against their own pre-pandemic level?
-- Towns averaging 100+ filings a year in 2018-2019, ranked by change to the 2023-2024 average.
SELECT town_name, county_name, avg_filings_2018_19, filings_2020, avg_filings_2023_24, pct_change_vs_2018_19
FROM vw_town_long_run
WHERE avg_filings_2018_19 >= 100
ORDER BY pct_change_vs_2018_19 DESC, town_name;
