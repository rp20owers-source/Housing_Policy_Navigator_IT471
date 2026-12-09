-- BUSINESS QUESTION 1
-- Which Massachusetts communities have the highest eviction filing rates, and where are filings concentrated?
-- Decision supported: where should outreach, legal-aid and rental-assistance resources be targeted first?
-- Rate = average annual filings 2024-2025 per 1,000 renter households (ACS 2020-2024).
-- Towns with fewer than 1,000 renter households are excluded to avoid small-number noise.
SELECT town_name,
       county_name,
       renter_households,
       ROUND(avg_annual_filings_2024_25, 0)          AS avg_annual_filings,
       filing_rate_per_1000_renters,
       rent_burden_30plus_pct,
       median_renter_income,
       ROUND(100.0 * avg_annual_filings_2024_25
             / SUM(avg_annual_filings_2024_25) OVER (), 1) AS share_of_state_filings_pct
FROM vw_town_profile
WHERE renter_households >= 1000
ORDER BY filing_rate_per_1000_renters DESC, town_name   -- town name breaks ties so the order is repeatable
LIMIT 15;
