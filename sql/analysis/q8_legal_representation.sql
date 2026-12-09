-- BUSINESS QUESTION 8: How often do landlords and tenants have a lawyer?
-- All cases filed each year (statewide outcome reports). Corporate landlords must use a lawyer.
SELECT year_key AS year,
       SUM(cases) FILTER (WHERE party_role = 'plaintiff') AS cases,
       ROUND(100.0 * SUM(cases) FILTER (WHERE party_role = 'plaintiff' AND has_attorney)
                   / SUM(cases) FILTER (WHERE party_role = 'plaintiff'), 1) AS landlords_with_lawyer_pct,
       ROUND(100.0 * SUM(cases) FILTER (WHERE party_role = 'defendant' AND has_attorney)
                   / SUM(cases) FILTER (WHERE party_role = 'defendant'), 1) AS tenants_with_lawyer_pct,
       ROUND(100.0 * SUM(cases) FILTER (WHERE party_role = 'plaintiff' AND party_type = 'corporate entity')
                   / SUM(cases) FILTER (WHERE party_role = 'plaintiff'), 1) AS corporate_landlord_pct
FROM fact_case_representation
GROUP BY year_key
ORDER BY year;
