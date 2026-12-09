-- DATA-QUALITY CHECK (supports trust in Questions 1-4)
-- Do two independent sources agree? Compare MAPC's Trial Court-based filing rates (Jan-Jun 2022,
-- Greater Boston towns) with this warehouse's 2022 town filings for the same towns.
WITH w AS (
    SELECT m.municipality_key, m.town_name, f.filings AS warehouse_filings_2022
    FROM fact_eviction_filings f JOIN dim_municipality m USING (municipality_key)
    WHERE f.year_key = 2022
)
SELECT COUNT(*)                                              AS towns_compared,
       SUM(p.filings_2022h1)                                 AS mapc_filings_jan_jun_2022,
       SUM(w.warehouse_filings_2022)                         AS warehouse_filings_full_2022,
       ROUND(SUM(w.warehouse_filings_2022) * 1.0 / NULLIF(SUM(p.filings_2022h1), 0), 2) AS ratio_full_year_to_half_year,
       ROUND(CORR(p.filings_2022h1, w.warehouse_filings_2022), 3) AS pearson_r_town_counts
FROM ref_mapc_filings_2022h1 p
JOIN w USING (municipality_key);
