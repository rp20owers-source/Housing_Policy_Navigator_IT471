-- BUSINESS QUESTION 2 (part d): How much of the difference between towns do affordability and housing measures explain together?
-- One row per town with 500+ renter households and every measure published (the model's input rows).
-- analysis/affordability_model.py fits a linear model of the filing rate on these six measures.
SELECT town_name, county_name, renter_households,
       filing_rate_per_1000_renters,
       median_renter_income,
       poverty_rate_pct,
       rent_burden_30plus_pct,
       rental_vacancy_rate_pct,
       renter_share_pct,
       renter_units_built_1980_later_pct
FROM vw_town_profile
WHERE renter_households >= 500
  AND median_renter_income IS NOT NULL
  AND poverty_rate_pct IS NOT NULL
  AND rent_burden_30plus_pct IS NOT NULL
  AND rental_vacancy_rate_pct IS NOT NULL
  AND renter_units_built_1980_later_pct IS NOT NULL
ORDER BY town_name;
