-- BUSINESS QUESTION 8 (part b): How large are money judgments in non-payment cases, and who wins them?
-- Judgments with a recorded dollar amount (nominal dollars, not adjusted for inflation).
SELECT j.year_key AS year,
       j.judgments_with_amount          AS nonpayment_judgments,
       j.avg_amount_usd                 AS avg_nonpayment_judgment_usd,
       ROUND(j.total_amount_usd / 1e6, 1) AS total_nonpayment_judgments_musd,
       s.disposed_cases,
       ROUND(100.0 * s.judgments_for_plaintiff
             / NULLIF(s.judgments_for_plaintiff + s.judgments_for_defendant, 0), 1) AS landlord_share_of_judgments_pct
FROM fact_judgments_by_cause j
JOIN dim_filing_cause c USING (cause_key)
JOIN fact_outcome_year_summary s USING (year_key)
WHERE c.cause_name = 'Non-payment'
ORDER BY year;
