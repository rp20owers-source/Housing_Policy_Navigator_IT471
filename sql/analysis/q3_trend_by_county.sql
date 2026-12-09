-- BUSINESS QUESTION 3
-- How have eviction filings changed from 2021 to 2025, and which counties have the highest rates?
-- Decision supported: is demand for eviction-prevention services rising or stable, and where?
--
-- COVERAGE NOTE: county counts include only filings whose location is given in the source
-- (75% of filings in 2021, 80-81% in 2022-23, 92% in 2024, 95% in 2025 - see q6_unallocated_quality).
-- Earlier-year county counts are therefore lower bounds, and the missing locations are not spread
-- evenly across counties, so a 2021-to-2025 county change would mostly measure better coverage.
-- The statewide trend (q3b) uses complete totals; county change is reported for 2024-2025 only.
SELECT c.county_name,
       SUM(CASE WHEN f.year_key = 2021 THEN f.filings END) AS located_filings_2021,
       SUM(CASE WHEN f.year_key = 2022 THEN f.filings END) AS located_filings_2022,
       SUM(CASE WHEN f.year_key = 2023 THEN f.filings END) AS located_filings_2023,
       SUM(CASE WHEN f.year_key = 2024 THEN f.filings END) AS located_filings_2024,
       SUM(CASE WHEN f.year_key = 2025 THEN f.filings END) AS located_filings_2025,
       ROUND(100.0 * (SUM(CASE WHEN f.year_key = 2025 THEN f.filings END)
                    - SUM(CASE WHEN f.year_key = 2024 THEN f.filings END))
             / NULLIF(SUM(CASE WHEN f.year_key = 2024 THEN f.filings END), 0), 1) AS change_2024_to_2025_pct,
       ROUND(1000.0 * SUM(CASE WHEN f.year_key = 2025 THEN f.filings END) / MAX(a.renter_households), 1) AS filings_per_1000_renters_2025,
       MAX(a.rent_burden_30plus_pct) AS rent_burden_30plus_pct
FROM fact_county_filings f
JOIN dim_county c USING (county_key)
JOIN fact_county_affordability a USING (county_key)
GROUP BY c.county_name
ORDER BY filings_per_1000_renters_2025 DESC, c.county_name;
